"""What is actually showing on the platforms right now.

Orrery's own daemon reports what it pushed. If an older status plugin is still in
charge (Hermes "live-status"), read what that one is showing instead, so Orrery
never claims a status that isn't really live.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from .paths import hermes_home, orrery_home
from .util import read_json

FRESH = 3600


def legacy_dir() -> Path:
    from .info import config
    c = config().get("live_status_dir")
    return Path(c).expanduser() if c else hermes_home() / "shared" / "status"


def legacy_active() -> bool:
    """True if the older live-status plugin is still updating statuses."""
    d = legacy_dir()
    if not d.is_dir():
        return False
    now = time.time()
    since = float((read_json(orrery_home() / "takeover.json", default={}) or {}).get("at", 0) or 0)
    for f in d.glob("*.json"):
        st = read_json(f, default={}) or {}
        at = float(st.get("at", 0) or 0)
        if now - at < FRESH and at > since:
            return True
    return False


def shown(name: str) -> Optional[dict]:
    """{'text', 'source'} for what's live now, or None if nothing reports it."""
    from .daemon import heartbeat
    b = heartbeat()
    if b and b.get("alive") and name in (b.get("agents") or {}):
        a = b["agents"][name]
        if a.get("connected", True):
            return {"text": a.get("text", ""), "source": "orrery"}
    st = read_json(legacy_dir() / f"{name.lower()}.json", default=None)
    since = float((read_json(orrery_home() / "takeover.json", default={}) or {}).get("at", 0) or 0)
    if isinstance(st, dict) and time.time() - float(st.get("at", 0) or 0) < FRESH and float(st.get("at", 0) or 0) > since:
        return {"text": st.get("task") or st.get("showing") or "", "source": "live-status"}
    return None


def daemon_problem() -> Optional[str]:
    """A short reason when Orrery's daemon is running but can't reach a platform."""
    from .daemon import heartbeat
    b = heartbeat()
    if not b or not b.get("alive"):
        return None
    if b.get("problem"):
        return b["problem"]
    for name, a in (b.get("agents") or {}).items():
        if not a.get("connected", True):
            return f"{name}: {a.get('error') or 'not connected yet'}"
    return None
