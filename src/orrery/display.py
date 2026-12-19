"""Display mode (company view): a read-only, big-screen page for a TV or second monitor — who's working,
today's numbers, the routine timeline, health scores and recent activity. Cycles on its own.

Share it with a separate display link: its key can only read /api/display (never change anything, never see
chats, memory, personas, logs or settings). Turn the link off or make a new one any time."""
from __future__ import annotations

import secrets
import time
from typing import Optional

from .info import config, routine_ok, routines, save_config, status_words

_CACHE: dict = {"at": 0.0, "value": None}


def settings() -> dict:
    d = dict(config().get("display") or {})
    return {"shared": bool(d.get("shared")), "key": d.get("key") if d.get("shared") else None, "title": d.get("title") or "Apoji Group",
            "show_costs": d.get("show_costs", True)}


def save(body: dict) -> dict:
    c = config()
    d = dict(c.get("display") or {})
    if "shared" in body:
        d["shared"] = bool(body["shared"])
        if d["shared"] and not d.get("key"):
            d["key"] = "dk_" + secrets.token_urlsafe(18)
    if body.get("new_key"):
        d["key"] = "dk_" + secrets.token_urlsafe(18)
    if "title" in body:
        d["title"] = str(body["title"])[:40] or "Apoji Group"
    if "show_costs" in body:
        d["show_costs"] = bool(body["show_costs"])
    c["display"] = d
    save_config(c)
    _CACHE["value"] = None
    return settings()


def key_ok(k: Optional[str]) -> bool:
    d = config().get("display") or {}
    return bool(d.get("shared") and d.get("key") and k and secrets.compare_digest(str(k), str(d["key"])))


def summary(force: bool = False) -> dict:
    if not force and _CACHE["value"] is not None and time.time() - _CACHE["at"] < 15:
        return _CACHE["value"]
    from .widget import summary as wsum
    s = settings()
    w = dict(wsum())
    w["agents"] = [dict(a) for a in w.get("agents", [])]
    try:
        from .healthscore import scores
        hs = scores()
    except Exception:  # noqa: BLE001
        hs = {}
    for a in w.get("agents", []):
        h = hs.get(a["name"]) or {}
        a["health"], a["health_grade"] = h.get("score"), h.get("grade")
    now = time.time()
    rs = routines()
    upcoming = [{"agent": r.agent, "name": r.name, "at": r.next_run.timestamp()} for r in rs if r.enabled and r.next_run][:8]
    recent = sorted([{"agent": r.agent, "name": r.name, "at": r.last_run.timestamp(), "ok": routine_ok(r.last_status),
                      "status": status_words(r.last_status, r.last_run)} for r in rs if r.last_run], key=lambda x: -x["at"])[:8]
    try:
        from .activity import recent as act
        feed = [{"agent": x["agent"], "title": x["title"], "at": x["at"], "live": x.get("live")} for x in act(12, 1)]
    except Exception:  # noqa: BLE001
        feed = []
    try:
        from .info import handoffs
        hs_open = sum(1 for h in handoffs() if h.status == "open")
    except Exception:  # noqa: BLE001
        hs_open = 0
    try:
        from .orbit import placement, rings
        rg, orb = rings(), placement()
    except Exception:  # noqa: BLE001
        rg, orb = [], {}
    out = {**w, "title": s["title"], "rings": rg, "orbit": orb, "upcoming": upcoming, "recent": recent, "activity": feed, "handoffs_open": hs_open, "now": now}
    if not s["show_costs"]:
        out.pop("cost_today", None)
        out.pop("daily", None)
    _CACHE.update(at=time.time(), value=out)
    return out
