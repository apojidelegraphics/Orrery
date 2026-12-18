"""Token use per agent, read straight from each Hermes profile's state.db (read-only)."""
from __future__ import annotations

import re
import sqlite3
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from .agents import Agent, discover

_CACHE: Dict[str, tuple] = {}
CACHE_SECONDS = 30


def _connect(path):
    for uri in (f"file:{path}?mode=ro", f"file:{path}?mode=ro&immutable=1"):
        try:
            con = sqlite3.connect(uri, uri=True, timeout=2)
            con.execute("SELECT 1 FROM sessions LIMIT 1")
            return con
        except sqlite3.Error:
            continue
    return None


def _rows(agent: Agent, since: float) -> List[dict]:
    db = agent.home / "state.db"
    if not db.exists():
        return []
    con = _connect(db)
    if con is None:
        return []
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(sessions)")}
        want = [c for c in ("id", "started_at", "last_activity_at", "ended_at", "input_tokens", "output_tokens",
                            "estimated_cost_usd", "actual_cost_usd", "model", "source") if c in cols]
        when = "COALESCE(" + ", ".join(c for c in ("last_activity_at", "ended_at", "started_at") if c in cols) + ")"
        cur = con.execute(f"SELECT {', '.join(want)}, {when} AS t FROM sessions WHERE {when} >= ? ORDER BY t", (since,))
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _tok(r: dict) -> int:
    return int(r.get("input_tokens") or 0) + int(r.get("output_tokens") or 0)


def _cost(r: dict) -> float:
    return float(r.get("actual_cost_usd") or r.get("estimated_cost_usd") or 0)


def summary(agents: Optional[List[Agent]] = None) -> dict:
    """{today, week, hourly[24], daily[7], agents: {name: {...}}} — tokens = input + output."""
    from .paths import hermes_home
    key = str(hermes_home())
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS and agents is None:
        return hit[1]
    now = datetime.now()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week0 = midnight - timedelta(days=6)
    hourly = [0] * 24
    daily = {(week0 + timedelta(days=i)).strftime("%Y-%m-%d"): 0 for i in range(7)}
    per: Dict[str, dict] = {}
    for a in agents or discover():
        rows = _rows(a, week0.timestamp())
        d = {"today": 0, "week": 0, "sessions_today": 0, "cost_today": 0.0, "cost_week": 0.0, "model": None,
             "last_active": None}
        for r in rows:
            t = float(r.get("t") or 0)
            dt = datetime.fromtimestamp(t)
            n, c = _tok(r), _cost(r)
            d["week"] += n
            d["cost_week"] += c
            day = dt.strftime("%Y-%m-%d")
            if day in daily:
                daily[day] += n
            if t >= midnight.timestamp():
                d["today"] += n
                d["cost_today"] += c
                d["sessions_today"] += 1
                hourly[dt.hour] += n
            if r.get("model"):
                d["model"] = r["model"]
            d["last_active"] = max(d["last_active"] or 0, t)
        d["cost_today"] = round(d["cost_today"], 4)
        d["cost_week"] = round(d["cost_week"], 4)
        per[a.name] = d
    out = {"today": sum(v["today"] for v in per.values()), "week": sum(v["week"] for v in per.values()),
           "cost_today": round(sum(v["cost_today"] for v in per.values()), 4),
           "hourly": hourly, "daily": [{"date": k, "tokens": v} for k, v in daily.items()], "agents": per}
    if agents is None:
        _CACHE[key] = (time.time(), out)
    return out


_JOB = re.compile(r"^cron_(.+)_\d{8}_\d{6}$")


def job_of(session_id) -> Optional[str]:
    """Hermes names routine sessions cron_<job id>_<YYYYmmdd_HHMMSS>."""
    m = _JOB.match(str(session_id or ""))
    return m.group(1) if m else None


def costs(days: int = 7) -> dict:
    """Tokens and cost by agent and by routine over the last `days` days, plus this week vs. the week before."""
    from .info import routines
    days = max(1, min(int(days or 7), 60))
    now = datetime.now()
    since = (now - timedelta(days=days)).timestamp()
    prev = (now - timedelta(days=days * 2)).timestamp()
    names = {(r.agent, r.id): r.name for r in routines()}
    by_agent: Dict[str, dict] = {}
    by_job: Dict[tuple, dict] = {}
    total = {"tokens": 0, "cost": 0.0, "prev_tokens": 0, "prev_cost": 0.0}
    for a in discover():
        ag = by_agent.setdefault(a.name, {"agent": a.name, "tokens": 0, "cost": 0.0, "sessions": 0, "routine_tokens": 0, "routine_cost": 0.0})
        windows = None
        for r in _rows(a, prev):
            t, n, c = float(r.get("t") or 0), _tok(r), _cost(r)
            if t < since:
                total["prev_tokens"] += n
                total["prev_cost"] += c
                continue
            total["tokens"] += n
            total["cost"] += c
            ag["tokens"] += n
            ag["cost"] += c
            ag["sessions"] += 1
            jid = job_of(r.get("id"))
            if not jid and r.get("source") == "cron":
                if windows is None:
                    from .history import cron_windows
                    windows = cron_windows(a, since)
                from .history import job_at
                jid = job_at(windows, float(r.get("started_at") or t))
            if jid or r.get("source") == "cron":
                ag["routine_tokens"] += n
                ag["routine_cost"] += c
            if jid:
                j = by_job.setdefault((a.name, jid), {"agent": a.name, "id": jid, "name": names.get((a.name, jid), jid),
                                                      "runs": 0, "tokens": 0, "cost": 0.0, "last": 0})
                j["runs"] += 1
                j["tokens"] += n
                j["cost"] += c
                j["last"] = max(j["last"], t)
    for d in list(by_agent.values()) + list(by_job.values()):
        for k in ("cost", "routine_cost"):
            if k in d:
                d[k] = round(d[k], 4)
    jobs = sorted(by_job.values(), key=lambda j: (-j["cost"], -j["tokens"]))
    for j in jobs:
        j["avg_tokens"] = j["tokens"] // max(1, j["runs"])
        j["avg_cost"] = round(j["cost"] / max(1, j["runs"]), 4)
    total["cost"], total["prev_cost"] = round(total["cost"], 4), round(total["prev_cost"], 4)
    return {"days": days, "total": total, "agents": sorted(by_agent.values(), key=lambda x: (-x["cost"], -x["tokens"])),
            "routines": jobs}
