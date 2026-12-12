"""Read-only views: routines, handoffs, health. Missing pieces are simply skipped."""
from __future__ import annotations

import re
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


def gateway() -> dict:
    """Is the Hermes gateway running? Cached for 30 s because asking hermes is slow."""
    import time
    if time.time() - _GW["at"] < 30 and _GW["value"] is not None:
        return _GW["value"]
    from .util import find_exe
    exe = find_exe("hermes")
    val = {"online": None, "detail": "hermes command not found"}
    if exe:
        try:
            r = subprocess.run([exe, "gateway", "status"], capture_output=True, text=True, timeout=12)
            txt = (r.stdout + r.stderr)
            low = txt.lower()
            up = r.returncode == 0 and any(w in low for w in ("running", "online", "active")) and "not running" not in low
            m = re.search(r"(?i)(?:uptime|up for|running for)[:\s]+([0-9][^\n,;)]*)", txt)
            val = {"online": up, "detail": (m.group(1).strip() if m else ("running" if up else "not running"))}
        except Exception:
            val = {"online": None, "detail": "couldn't ask hermes"}
    _GW.update(at=time.time(), value=val)
    return val


# ---------- routines ----------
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
    files = sorted(list(d.glob("H-*.md")) + list((d / "Done").glob("H-*.md")), key=lambda p: p.stat().st_mtime, reverse=True)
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
    for a in agents:
        if (a.home / "plugins" / "live-status").is_dir():
            checks.append(Check(f"{a.name}: old live-status plugin", None,
                                "present — fine if disabled; if it's on, it fights Orrery over the status"))
    d = handoffs_dir()
    checks.append(Check("Handoffs folder", True if d else None,
                        str(d) if d else "optional: set handoffs_dir in ~/.hermes/orrery/config.json"))
    return checks
