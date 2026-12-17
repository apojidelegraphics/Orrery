"""Status presets per ring: one tap sets the same custom status on every agent in a ring."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import List, Optional

from . import store
from .info import config, save_config
from .orbit import placement, rings

STARTERS = [{"text": "Heads down — back soon", "minutes": 120}, {"text": "Off for the night", "minutes": 0},
            {"text": "On a break", "minutes": 30}]


def presets() -> List[dict]:
    p = config().get("ring_presets")
    return p if isinstance(p, list) else [dict(x) for x in STARTERS]


def save_presets(items: list) -> List[dict]:
    clean = []
    for x in items or []:
        if isinstance(x, dict) and str(x.get("text", "")).strip():
            clean.append({"text": str(x["text"]).strip()[:store.MAX_LEN],
                          "minutes": max(0, min(7 * 1440, int(x.get("minutes") or 0)))})
    c = config()
    c["ring_presets"] = clean[:12]
    save_config(c)
    return c["ring_presets"]


def ring_agents(ring_id: str) -> List[str]:
    ids = {r["id"] for r in rings()}
    if ring_id not in ids:
        raise ValueError("no such ring")
    return list(placement().get(ring_id) or [])


def set_ring(ring_id: str, text: Optional[str], minutes: int = 0) -> dict:
    """text None or empty clears the custom status on that ring."""
    names = ring_agents(ring_id)
    until = datetime.now() + timedelta(minutes=minutes) if minutes else None
    for n in names:
        if text:
            store.set_custom(n, text, until)
        else:
            store.clear_custom(n)
    return {"ring": ring_id, "agents": names, "text": text or None,
            "until": until.isoformat(timespec="seconds") if until else None}
