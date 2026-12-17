"""Health check-ups: find the things that quietly break a Hermes team, and fix them in one click where we can.

Each problem is {id, level, title, detail, fix?}. `fix` names an action for `apply_fix`.
Never returns secrets: env values are only shown when they're folder paths, and tokens are compared by hash.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from .agents import discover, find
from .paths import hermes_home, orrery_home
from .util import find_exe, read_env

PATH_KEY = re.compile(r"(_PATH|_DIR|_ROOT|_VAULT|_FOLDER)$")
TOKEN_KEYS = ("DISCORD_BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "SLACK_BOT_TOKEN", "MATTERMOST_TOKEN", "MATRIX_ACCESS_TOKEN")
_CACHE: Dict[str, object] = {"at": 0.0, "value": None}


def _p(pid, level, title, detail, fix=None):
    return {"id": pid, "level": level, "title": title, "detail": detail, **({"fix": fix} if fix else {})}


_DATED = re.compile(r"\[?(\d{4}-\d\d-\d\d)[ T](\d\d)")
_FIXED = re.compile(r"\b(ok|succeeded|backed up)\b", re.I)


def _recent_log_lines(pattern: str, hours: int = 24, limit: int = 4000) -> List[str]:
    """Matching lines from the last `hours`. A line with no date of its own takes the date of the
    last dated line above it, and is left out if there is none (an old log with no dates can't
    prove a problem is still happening). A later dated "ok" line in the same file clears what came before it."""
    rx = re.compile(pattern)
    cutoff = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H")
    out = []
    files = list((hermes_home() / "logs").glob("*.log")) + list((hermes_home() / "shared").glob("*.log"))
    from .logs import tail
    for f in files:
        try:
            if time.time() - f.stat().st_mtime > hours * 3600:
                continue
            found, stamp = [], None
            for line in tail(f, lines=limit):
                m = _DATED.match(line)
                if m:
                    stamp = f"{m.group(1)} {m.group(2)}"
                    if _FIXED.search(line) and not rx.search(line):
                        found = []          # it worked after those errors: they're history
                        continue
                if rx.search(line) and stamp and stamp >= cutoff:
                    found.append(f"{f.name}: {line[:240]}")
            out += found
        except OSError:
            continue
    return out


def run(force: bool = False) -> List[dict]:
    if not force and _CACHE["value"] is not None and time.time() - float(_CACHE["at"]) < 300:
        return list(_CACHE["value"])  # type: ignore[arg-type]
    out: List[dict] = []
    agents = discover()
    if not find_exe("hermes"):
        out.append(_p("hermes-missing", "error", "The hermes command isn't installed where Orrery can find it",
                      "Orrery looks in your PATH, ~/.local/bin, /opt/homebrew/bin and ~/.hermes/hermes-agent/venv/bin."))
    # gateway
    try:
        from .info import gateway
        g = gateway()
        if g.get("online") is False:
            out.append(_p("gateway-down", "error", "The Hermes gateway isn't running",
                          "Your agents can't read or answer messages until it's back.", {"action": "restart_gateway", "label": "Restart it"}))
    except Exception:
        pass
    # status service
    try:
        from .daemon import heartbeat
        b = heartbeat()
        if not (b and b.get("alive")):
            out.append(_p("service-off", "warn", "Orrery's status service isn't running",
                          "Statuses won't reach Discord or Telegram, and the phone app can't connect.", {"action": "start_service", "label": "Start it"}))
    except Exception:
        pass
    # plugin
    from .setup import PLUGIN_NAME
    missing = [a.name for a in agents if not a.is_default and not (a.home / "plugins" / PLUGIN_NAME).is_dir()]
    if missing:
        out.append(_p("plugin-missing", "warn", f"The Orrery plugin is missing from {', '.join(missing)}",
                      "Without it, live tasks and plan limits don't show for those agents.", {"action": "install_plugin", "label": "Install it"}))
    # folder paths in .env that point nowhere (like a renamed Obsidian vault)
    stale: Dict[tuple, List[str]] = {}
    envs = [(a.name, a.home / ".env") for a in agents]
    if (hermes_home() / ".env").exists() and not any(a.home == hermes_home() for a in agents):
        envs.append(("(shared)", hermes_home() / ".env"))
    for who, envp in envs:
        for k, v in read_env(envp).items():
            if PATH_KEY.search(k) and v and (v.startswith("/") or v.startswith("~")):
                p = Path(os.path.expanduser(v))
                if not p.exists():
                    stale.setdefault((k, v), []).append(who)
    for (k, v), who in stale.items():
        parent = Path(os.path.expanduser(v)).parent
        near = sorted(x.name for x in parent.iterdir() if x.is_dir() and not x.name.startswith("."))[:8] if parent.is_dir() else []
        out.append(_p(f"path-{hashlib.sha1((k + v).encode()).hexdigest()[:8]}", "error",
                      f"{k} points to a folder that doesn't exist", f"{v} (used by {', '.join(who)})" +
                      (f". Folders next to it: {', '.join(near)}" if near else ""),
                      {"action": "repoint_path", "label": "Choose the right folder", "args": {"key": k, "old": v, "choices": [str(parent / n) for n in near]}}))
    # same bot token in two agents
    seen: Dict[str, List[str]] = {}
    for a in agents:
        env = read_env(a.home / ".env")
        for k in TOKEN_KEYS:
            if env.get(k):
                seen.setdefault(k + hashlib.sha256(env[k].encode()).hexdigest()[:16], []).append(a.name)
    for key, who in seen.items():
        if len(who) > 1:
            out.append(_p(f"dupe-{key[-8:]}", "error", f"{' and '.join(who)} share one bot token",
                          "Two agents on one bot fight over the connection and drop messages. Give each its own bot (Agents → Edit setup → Where it talks)."))
    # routines that failed last time
    try:
        from .info import routines
        for r in routines(agents):
            if r.enabled and r.last_status and r.last_status not in ("ok", "success", "skipped", "running"):
                out.append(_p(f"routine-{r.agent}-{r.id}", "warn", f"{r.agent}: routine “{r.name}” didn't finish last time",
                              f"Last result: {r.last_status}" + (f" ({r.last_run:%a %H:%M})" if r.last_run else ""),
                              {"action": "run_routine", "label": "Run it again", "args": {"agent": r.agent, "id": r.id}}))
    except Exception:
        pass
    # macOS privacy blocks and iCloud files that aren't downloaded
    perm = _recent_log_lines(r"Operation not permitted|PermissionError: \[Errno 1\]")
    if perm:
        out.append(_p("macos-privacy", "warn", "macOS is blocking a background job from your files",
                      f"{len(perm)} “Operation not permitted” lines in the last day, e.g. {perm[-1][:180]}. "
                      "Give the program Full Disk Access (System Settings → Privacy & Security).",
                      {"action": "open_fda", "label": "Open Full Disk Access"}))
    icloud = _recent_log_lines(r"Resource deadlock avoided|\[Errno 11\]|os error 11")
    if icloud:
        out.append(_p("icloud-offloaded", "warn", "Some files are only in iCloud, so agents can't read them",
                      f"{len(icloud)} “Resource deadlock avoided” lines in the last day. Download them now, then right-click the folder in Finder → Keep Downloaded.",
                      {"action": "download_icloud", "label": "Download them now"}))
    # disk
    try:
        free = shutil.disk_usage(str(Path.home())).free
        if free < 5 * 1024 ** 3:
            out.append(_p("disk-low", "warn", f"Only {free / 1024 ** 3:.1f} GB free on this disk",
                          "Hermes logs, backups and sessions stop saving when the disk fills up."))
    except OSError:
        pass
    _CACHE.update(at=time.time(), value=out)
    return list(out)


def _icloud_paths() -> List[Path]:
    paths = set()
    for a in discover():
        for k, v in read_env(a.home / ".env").items():
            if PATH_KEY.search(k) and "Mobile Documents" in (v or ""):
                p = Path(os.path.expanduser(v))
                if p.is_dir():
                    paths.add(p)
    return sorted(paths)


def apply_fix(action: str, args: Optional[dict] = None) -> dict:
    args = args or {}
    if action == "restart_gateway":
        from .info import restart_gateway
        ok, msg = restart_gateway()
        return {"ok": ok, "message": msg}
    if action == "start_service":
        from .setup import install_service
        lines: List[str] = []
        ok = install_service(lines.append)
        return {"ok": ok, "message": "; ".join(lines)}
    if action == "install_plugin":
        from .setup import install_plugin
        lines = []
        install_plugin(lines.append)
        return {"ok": True, "message": "; ".join(lines) + ". Restart your agents to load it."}
    if action == "run_routine":
        from .info import routine_action
        a = find(str(args.get("agent", "")))
        if not a:
            raise ValueError("no such agent")
        ok, msg = routine_action(a, str(args.get("id", "")), "run")
        return {"ok": ok, "message": msg}
    if action == "repoint_path":
        from .platforms import write_env
        key, old, new = str(args.get("key", "")), str(args.get("old", "")), os.path.expanduser(str(args.get("new", "")).strip())
        if not PATH_KEY.search(key):
            raise ValueError("only folder settings can be changed here")
        if not new or not Path(new).is_dir():
            raise ValueError("That folder doesn't exist")
        changed = []
        for a in discover():
            if read_env(a.home / ".env").get(key) == old:
                write_env(a.home, {key: new}, {key})
                changed.append(a.name)
        root = hermes_home()
        if read_env(root / ".env").get(key) == old and not any(a.home == root for a in discover()):
            write_env(root, {key: new}, {key})
            changed.append("shared .env")
        _CACHE.update(at=0.0, value=None)
        return {"ok": bool(changed), "message": f"Updated {key} for {', '.join(changed) or 'nobody'}. Restart your agents to use it."}
    if action == "download_icloud":
        n = 0
        t0 = time.time()
        for base in _icloud_paths():
            for p in base.rglob("*"):
                if time.time() - t0 > 90:
                    break
                if p.is_file() and not p.name.startswith("."):
                    try:
                        with open(p, "rb") as f:
                            f.read(1)
                        n += 1
                    except OSError:
                        pass
        _CACHE.update(at=0.0, value=None)
        return {"ok": True, "message": f"Asked iCloud for {n} files. Big folders can take a few minutes to finish."}
    if action == "open_fda":
        return {"ok": True, "open": "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"}
    raise ValueError("unknown fix")
