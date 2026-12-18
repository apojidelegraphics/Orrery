"""A 0–100 health score for each agent, from things Orrery already reads:
routines that worked in the last 7 days, errors in Hermes' logs today, whether its chat connection is up,
today's budget, and how recently it did anything. Each score comes with the reasons, so you can act on it."""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Dict, List

from .agents import discover
from .paths import hermes_home
from .sqlsnap import snapshot

_CACHE: dict = {"at": 0.0, "value": None}


def _runs7(agent) -> tuple:
    ok = bad = 0
    since = time.time() - 7 * 86400
    with snapshot(agent.home / "cron" / "executions.db") as con:
        if con is None:
            return 0, 0
        try:
            for st, started in con.execute("SELECT status, started_at FROM executions"):
                try:
                    t = datetime.fromisoformat(str(started)).timestamp()
                except (TypeError, ValueError):
                    continue
                if t < since:
                    continue
                if st == "completed":
                    ok += 1
                elif st in ("failed", "missed", "unknown"):
                    bad += 1
        except Exception:  # noqa: BLE001
            return 0, 0
    return ok, bad


def _errors_today(names: List[str]) -> Dict[str, int]:
    out = {n: 0 for n in names}
    today = datetime.now().strftime("%Y-%m-%d")
    p = hermes_home() / "logs" / "errors.log"
    if not p.exists():
        p = hermes_home() / "logs" / "gateway.error.log"
    try:
        from .logs import tail
        lines = tail(p, lines=4000)
    except Exception:  # noqa: BLE001
        return out
    pats = {n: re.compile(rf"(profile {re.escape(n)}\b|\[{re.escape(n)}\]|profiles/{re.escape(n)}/)", re.I) for n in names}
    for line in lines:
        if not line.startswith(today) or not re.search(r"\b(ERROR|CRITICAL)\b", line):
            continue
        for n, rx in pats.items():
            if rx.search(line):
                out[n] += 1
    return out


def scores(force: bool = False) -> Dict[str, dict]:
    if not force and _CACHE["value"] is not None and time.time() - _CACHE["at"] < 120:
        return _CACHE["value"]
    from . import store
    from .daemon import heartbeat
    agents = discover()
    beat = (heartbeat() or {}).get("agents") or {}
    errs = _errors_today([a.name for a in agents])
    try:
        from .guard import budget
        b = budget()
    except Exception:  # noqa: BLE001
        b = {"on": False}
    out = {}
    for a in agents:
        pts, why = 100, []
        ok, bad = _runs7(a)
        if ok + bad:
            lost = round(40 * bad / (ok + bad))
            if lost:
                pts -= lost
                why.append(f"{bad} of {ok + bad} routine runs failed this week")
        e = errs.get(a.name, 0)
        if e:
            lost = min(20, 4 + e)
            pts -= lost
            why.append(f"{e} error{'s' if e != 1 else ''} in Hermes' log today")
        hb = beat.get(a.name) or {}
        if hb and hb.get("connected") is False:
            pts -= 20
            why.append("not connected to " + ", ".join(hb.get("platforms") or ["its chat platform"]) + (f" ({hb.get('error')})" if hb.get("error") else ""))
        if b.get("on"):
            lim = (b.get("agents") or {}).get(a.name)
            spent = (b.get("spend") or {}).get(a.name, 0)
            if a.name in (b.get("paused") or {}):
                pts -= 10
                why.append("over today's budget (routines paused)")
            elif lim and spent >= lim * (b.get("warn_at", 80) / 100):
                pts -= 5
                why.append("close to today's budget")
        last = store.last_activity(a.name)
        if last and time.time() - last > 3 * 86400:
            pts -= 10
            why.append("hasn't done anything for 3+ days")
        pts = max(0, min(100, pts))
        out[a.name] = {"score": pts, "grade": "good" if pts >= 85 else "fair" if pts >= 60 else "poor",
                       "why": why or ["all good"], "runs_ok": ok, "runs_failed": bad, "errors_today": e}
    _CACHE.update(at=time.time(), value=out)
    return out
