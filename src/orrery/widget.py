"""A small read-only summary for the iPhone widget (GET /api/widget, no key).

Only answers when you turn on "Share a summary with my iPhone widget" on the Phone page, and only
devices on your Tailscale can reach it. It holds what your agents already show on Discord (their
status line), counts, and the next routine. No messages, personas, keys, settings or logs.
"""
from __future__ import annotations

import time
from datetime import datetime

from .info import routine_ok
from . import __version__, store
from .agents import discover
from .info import routines

_CACHE: dict = {"at": 0.0, "value": None}


def _short(t: str, n: int = 60) -> str:
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def summary() -> dict:
    if _CACHE["value"] is not None and time.time() - _CACHE["at"] < 20:
        return _CACHE["value"]
    from .usage import summary as usage
    use = usage()
    data = store.load()
    rs = routines()
    now = datetime.now()
    busy = store.presence_settings(data)["working"]
    agents = []
    for a in discover():
        st = store.resolve(a.name)
        pres = store.presence(a.name, st, data=data)
        nxt = min((r for r in rs if r.agent == a.name and r.enabled and r.next_run), key=lambda r: r.next_run, default=None)
        agents.append({"name": a.name, "title": a.title, "presence": pres, "working": pres == busy,
                       "kind": st.kind, "status": _short(st.text), "tokens": int((use["agents"].get(a.name) or {}).get("today", 0)),
                       "next": {"name": _short(nxt.name, 40), "at": nxt.next_run.isoformat()} if nxt else None})
    upcoming = sorted((r for r in rs if r.enabled and r.next_run and r.next_run >= now), key=lambda r: r.next_run)[:6]
    failed = [r for r in rs if r.enabled and not routine_ok(r.last_status)]
    try:
        from .info import gateway
        gw = gateway().get("online")
    except Exception:  # noqa: BLE001
        gw = None
    try:
        from .checkups import run as checkups
        issues = [c for c in checkups() if c.get("level") in ("error", "warn", "warning")]
    except Exception:  # noqa: BLE001
        issues = []
    out = {"v": 1, "version": __version__, "at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "gateway": gw, "agents": agents,
           "working": sum(1 for a in agents if a["working"]),
           "tokens_today": int(use.get("today") or 0), "cost_today": round(float(use.get("cost_today") or 0), 2),
           "daily": [int(d["tokens"]) for d in use.get("daily", [])][-7:],
           "routines": {"count": sum(1 for r in rs if r.enabled), "failed": len(failed),
                        "next": [{"agent": r.agent, "name": _short(r.name, 40), "at": r.next_run.isoformat()} for r in upcoming]},
           "health": {"issues": len(issues), "top": _short(issues[0]["title"], 70) if issues else None}}
    _CACHE.update(at=time.time(), value=out)
    return out
