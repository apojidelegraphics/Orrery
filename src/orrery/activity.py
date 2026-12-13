"""Recent conversations across all agents, from each profile's Hermes state.db (read-only)."""
from __future__ import annotations

import time
from typing import List, Optional

from .agents import Agent, discover
from .usage import _connect

WANT = ("id", "title", "source", "model", "started_at", "ended_at", "last_activity_at", "message_count",
        "tool_call_count", "input_tokens", "output_tokens", "last_activity_description", "end_reason", "chat_type")


def _rows(agent: Agent, since: float, limit: int) -> List[dict]:
    db = agent.home / "state.db"
    if not db.exists():
        return []
    con = _connect(db)
    if con is None:
        return []
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(sessions)")}
        have = [c for c in WANT if c in cols]
        when = "COALESCE(" + ", ".join(c for c in ("last_activity_at", "ended_at", "started_at") if c in cols) + ")"
        cur = con.execute(f"SELECT {', '.join(have)}, {when} AS t FROM sessions WHERE {when} >= ? ORDER BY t DESC LIMIT ?",
                          (since, limit))
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    except Exception:
        return []
    finally:
        con.close()


def recent(limit: int = 60, days: int = 3, agents: Optional[List[Agent]] = None) -> List[dict]:
    since = time.time() - days * 86400
    out = []
    now = time.time()
    for a in agents or discover():
        for r in _rows(a, since, limit):
            t = float(r.get("t") or 0)
            out.append({
                "agent": a.name, "id": str(r.get("id") or "")[-12:],
                "title": (r.get("title") or r.get("last_activity_description") or "").strip()[:140] or "(untitled)",
                "doing": (r.get("last_activity_description") or "")[:140],
                "source": r.get("source") or "", "model": r.get("model") or "",
                "at": t, "started": float(r.get("started_at") or 0) or None,
                "messages": int(r.get("message_count") or 0), "tools": int(r.get("tool_call_count") or 0),
                "tokens": int(r.get("input_tokens") or 0) + int(r.get("output_tokens") or 0),
                "live": not r.get("ended_at") and now - t < 600,
            })
    out.sort(key=lambda x: -x["at"])
    return out[:limit]
