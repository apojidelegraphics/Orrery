"""Read-only views: routines, handoffs, health. Missing pieces are simply skipped."""
from __future__ import annotations

import re
import time
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .agents import Agent, discover
from .paths import hermes_home, orrery_home
from .util import read_json


# ---------- config ----------
def config() -> dict:
    return read_json(orrery_home() / "config.json", default={}) or {}


def save_config(c: dict) -> None:
    from .util import write_json
    write_json(orrery_home() / "config.json", c)


_GW = {"at": 0.0, "value": None}


def _iso_age(v) -> Optional[float]:
    try:
        from datetime import timezone
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - t).total_seconds()
    except (TypeError, ValueError):
        return None


def _human(sec: float) -> str:
    sec = int(max(0, sec))
    d, h, m = sec // 86400, (sec % 86400) // 3600, (sec % 3600) // 60
    return f"{d}d {h}h" if d else f"{h}h {m}m" if h else f"{max(m, 1)}m"


def gateway() -> dict:
    """Is the Hermes gateway running? Reads Hermes' own gateway_state.json (refreshed every minute while it runs);
    falls back to asking `hermes gateway status`. Cached for 30 s."""
    import time
    if time.time() - _GW["at"] < 30 and _GW["value"] is not None:
        return _GW["value"]
    val = None
    beacon = read_json(orrery_home() / "state" / "_gateway.json", default=None)
    if isinstance(beacon, dict) and time.time() - float(beacon.get("at", 0) or 0) < 150:
        started = float(beacon.get("started") or 0)
        val = {"online": True, "detail": _human(time.time() - started) if started else "running", "pid": beacon.get("pid")}
        _GW.update(at=time.time(), value=val)
        return val
    root = hermes_home()
    files = [root / "gateway_state.json"] + sorted((root / "profiles").glob("*/gateway_state.json"))
    best = None
    for f in files:
        st = read_json(f, default=None)
        if not isinstance(st, dict):
            continue
        age = _iso_age(st.get("updated_at"))
        live = st.get("gateway_state") in ("running", "degraded") and age is not None and age < 180
        if live and (best is None or st.get("gateway_state") == "running"):
            best = st
    if best:
        up = None
        try:
            started = float(best.get("start_time") or 0)
            if started > 1e11:          # macOS/Windows: epoch in centiseconds
                started /= 100
            if 1e9 < started < time.time() + 60:
                up = _human(time.time() - started)
        except (TypeError, ValueError):
            pass
        val = {"online": True, "detail": up or best.get("gateway_state"), "state": best.get("gateway_state"),
               "active_agents": best.get("active_agents")}
    elif any(f.exists() for f in files):
        val = {"online": False, "detail": "not running"}
    if val is None:
        from .util import find_exe
        exe = find_exe("hermes")
        val = {"online": None, "detail": "hermes command not found"}
        if exe:
            try:
                r = subprocess.run([exe, "gateway", "status"], capture_output=True, text=True, timeout=15)
                low = (r.stdout + r.stderr).lower()
                up = any(w in low for w in ("running", "online", "active", "pid")) and not any(
                    w in low for w in ("not running", "stopped", "inactive", "not loaded"))
                val = {"online": up, "detail": "running" if up else "not running"}
            except Exception:
                val = {"online": None, "detail": "couldn't ask hermes"}
    _GW.update(at=time.time(), value=val)
    return val


def discord_reconnects_today() -> dict:
    """Hermes' own count of Discord connections it had to restart today, per agent (from gateway.error.log)."""
    out: dict = {}
    p = hermes_home() / "logs" / "gateway.error.log"
    if not p.exists():
        return out
    today = datetime.now().strftime("%Y-%m-%d")
    rx = re.compile(r"Fatal discord adapter error for (?:multiplexed profile )?(\S+) \((\w+)\)")
    try:
        from .logs import tail
        for line in tail(p, lines=5000):
            if line.startswith(today):
                m = rx.search(line)
                if m:
                    out[m.group(1)] = out.get(m.group(1), 0) + 1
    except OSError:
        pass
    return out


# ---------- routines ----------
def deliver_label(v: str) -> str:
    """'discord:1580215172557963499,bot-chat:effie' -> 'Discord …3499 · bot chat (effie)'"""
    out = []
    for part in [p.strip() for p in str(v or "").split(",") if p.strip()]:
        kind, _, rest = part.partition(":")
        k = kind.lower()
        if k in ("discord", "telegram", "slack", "signal", "matrix", "whatsapp", "email"):
            out.append(k.capitalize() + (f" …{rest[-4:]}" if rest else ""))
        elif k in ("bot-chat", "bot_chat"):
            out.append(f"bot chat ({rest})" if rest else "bot chat")
        elif k == "local":
            out.append("saved locally")
        else:
            out.append(part)
    return " · ".join(out) or "—"


def hermes_cmd(agent: Agent, *args: str, timeout: int = 60):
    """Run a hermes command for one agent's profile. Returns (ok, short message)."""
    from .util import find_exe
    exe = find_exe("hermes")
    if not exe:
        return False, "hermes command not found"
    cmd = [exe] + ([] if agent.is_default else ["-p", agent.name]) + list(args)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        return False, f"hermes didn't answer ({type(e).__name__})"
    msg = (r.stdout + r.stderr).strip().splitlines()
    return r.returncode == 0, (msg[-1][:300] if msg else ("done" if r.returncode == 0 else "failed"))


OK_STATUSES = {"", "ok", "success", "completed", "skipped", "running", "claimed", "delivered", "delivery_queued", "queued"}
STATUS_WORDS = {"delivery_queued": "done · handed to the gateway to send", "delivery_failed": "done · couldn't send",
                "ok": "ok", "error": "error", "skipped": "skipped", "missed": "missed"}


def routine_ok(status) -> bool:
    """Did the last run work? `delivery_queued` means it ran and the gateway sends the result: not a failure."""
    return str(status or "").lower() in OK_STATUSES


FRESH_HOURS = 6      # 1.1.1: "handed to the gateway to send" only while it's news; after that a run that worked just says "done"


def status_words(status, at=None) -> str:
    s = str(status or "")
    if at is not None and s in ("delivery_queued", "delivered"):
        try:
            ts = at.timestamp() if hasattr(at, "timestamp") else float(at)
            if time.time() - ts > FRESH_HOURS * 3600:
                return "done"
        except (TypeError, ValueError, OSError):
            pass
    return STATUS_WORDS.get(s, s.replace("_", " "))


def routine_action(agent: Agent, job_id: str, action: str):
    if action not in ("run", "pause", "resume"):
        raise ValueError("action must be run, pause or resume")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", job_id or ""):
        raise ValueError("bad routine id")
    return hermes_cmd(agent, "cron", action, job_id)


def restart_gateway():
    from .util import find_exe
    exe = find_exe("hermes")
    if not exe:
        return False, "hermes command not found"
    try:
        r = subprocess.run([exe, "gateway", "restart"], capture_output=True, text=True, timeout=180)
        _GW.update(at=0, value=None)
        return r.returncode == 0, "Gateway restarted" if r.returncode == 0 else ((r.stdout + r.stderr).strip().splitlines() or ["restart failed"])[-1][:300]
    except Exception as e:
        return False, f"restart didn't finish ({type(e).__name__})"

@dataclass
class Routine:
    agent: str
    id: str
    name: str
    schedule: str
    enabled: bool
    next_run: Optional[datetime]
    last_run: Optional[datetime]
    last_status: str
    deliver: str
    gated: bool


def _dt(v) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(v).astimezone().replace(tzinfo=None) if v else None
    except (TypeError, ValueError):
        return None


def routines(agents: Optional[List[Agent]] = None) -> List[Routine]:
    out = []
    for a in agents or discover():
        for j in a.cron_jobs():
            if not isinstance(j, dict):
                continue
            sch = j.get("schedule_display") or (j.get("schedule") or {}).get("display") or str(j.get("schedule", ""))
            out.append(Routine(a.name, str(j.get("id", "")), j.get("name") or "(unnamed)", sch,
                               bool(j.get("enabled", True)) and j.get("state") != "paused",
                               _dt(j.get("next_run_at")), _dt(j.get("last_run_at")),
                               j.get("last_status") or "", str(j.get("deliver") or ""), bool(j.get("script"))))
    out.sort(key=lambda r: (r.next_run is None, r.next_run or datetime.max))
    return out


# ---------- handoffs ----------
@dataclass
class Handoff:
    id: str
    sender: str
    receiver: str
    title: str
    status: str
    created: str
    path: Path


def handoffs_dir() -> Optional[Path]:
    c = config().get("handoffs_dir")
    if c:
        return Path(c).expanduser()
    bridge = read_json(hermes_home() / "shared" / "handoff-bridge.json", default={}) or {}
    if bridge.get("vault"):
        p = Path(bridge["vault"]).expanduser() / "_System" / "Handoffs"
        if p.is_dir():
            return p
    return None


def _front(text: str) -> dict:
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    out = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                out[k.strip()] = v.strip().strip('"')
    return out


def handoffs(limit: int = 50) -> List[Handoff]:
    d = handoffs_dir()
    if not d:
        return []
    files = sorted(list(d.glob("H-*.md")) + list((d / "Done").glob("H-*.md")) + list((d / "Declined").glob("H-*.md")), key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for p in files[:limit]:
        try:
            t = p.read_text(encoding="utf-8")
        except OSError:
            continue
        f = _front(t)
        title = f.get("title") or next((l.lstrip("# ").strip() for l in t.splitlines() if l.startswith("# ")), p.stem)
        out.append(Handoff(p.stem, f.get("from", "?"), f.get("to", "?"), title, f.get("status", "open"),
                           f.get("created", ""), p))
    return out


HANDOFF_STATES = {"open": None, "done": "Done", "declined": "Declined"}


def move_handoff(hid: str, status: str) -> Handoff:
    """Change a handoff's status (open, done, declined): edits `status:` in its frontmatter and moves the
    file to Done/ or Declined/ (or back to the main folder), the way the agents' own plugin does."""
    if status not in HANDOFF_STATES:
        raise ValueError("status must be open, done or declined")
    if not re.fullmatch(r"H-[A-Za-z0-9_.-]{1,80}", hid or ""):
        raise ValueError("bad handoff id")
    h = next((x for x in handoffs(limit=500) if x.id == hid), None)
    if not h:
        raise ValueError("no such handoff")
    text = h.path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    if m:
        front = m.group(1)
        front = re.sub(r"(?m)^status:.*$", f"status: {status}", front) if re.search(r"(?m)^status:", front) else front + f"\nstatus: {status}"
        text = "---\n" + front + "\n---" + text[m.end():]
    else:
        text = f"---\nstatus: {status}\n---\n" + text
    d = handoffs_dir()
    sub = HANDOFF_STATES[status]
    dest_dir = d / sub if sub else d
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / h.path.name
    tmp = dest.with_name("." + dest.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(dest)
    if dest != h.path:
        try:
            h.path.unlink()
        except OSError:
            pass
    h.status, h.path = status, dest
    return h


# ---------- health ----------
@dataclass
class Check:
    name: str
    ok: Optional[bool]   # None = unknown / not set up
    detail: str


def health() -> List[Check]:
    from .daemon import heartbeat
    checks = [Check("Hermes home", hermes_home().is_dir(), str(hermes_home()))]
    agents = discover()
    checks.append(Check("Agents found", bool(agents), ", ".join(a.name for a in agents) or "none"))
    from .util import find_exe
    hermes = find_exe("hermes")
    checks.append(Check("hermes command", bool(hermes), hermes or "not on PATH"))
    if hermes:
        g = gateway()
        checks.append(Check("Gateway", g["online"], g["detail"]))
    b = heartbeat()
    checks.append(Check("Status daemon", b["alive"] if b else None,
                        f"last tick {b['seen']}" if b else "not started (orrery daemon)"))
    from .live import daemon_problem, legacy_active
    prob = daemon_problem()
    if prob:
        checks.append(Check("Status service", False, prob))
    from .util import use_bundled_certs
    use_bundled_certs()
    import os
    import ssl
    ca = os.environ.get("SSL_CERT_FILE") or ssl.get_default_verify_paths().cafile
    checks.append(Check("HTTPS certificates", bool(ca and os.path.exists(ca)), ca or "none found"))
    if legacy_active():
        checks.append(Check("Who controls statuses", False,
                            "the older live-status plugin, not Orrery — run: orrery setup --replace-live-status"))
    elif b and b["alive"]:
        checks.append(Check("Who controls statuses", True, "Orrery"))
    if b and b.get("alive"):
        ag = b.get("agents") or {}
        dc = [n for n, a in ag.items() if "discord" in (a.get("platforms") or [])]
        via = [n for n in dc if ag[n].get("via") == "hermes"]
        if dc:
            checks.append(Check("Discord statuses sent through", len(via) == len(dc),
                                f"Hermes' own connection for {len(via)} of {len(dc)} agents"
                                + ("" if len(via) == len(dc) else " (the rest use Orrery's own connection, where idle can't show; run orrery setup --restart)")))
    rc = discord_reconnects_today()
    if rc:
        worst = sorted(rc.items(), key=lambda kv: -kv[1])
        checks.append(Check("Discord reconnects today", False if worst[0][1] >= 5 else True,
                            ", ".join(f"{n} {c}" for n, c in worst) + " (Hermes restarts a bot's connection when Discord goes quiet)"))
    d = handoffs_dir()
    checks.append(Check("Handoffs folder", True if d else None,
                        str(d) if d else "optional: set handoffs_dir in ~/.hermes/orrery/config.json"))
    return checks
