"""Things worth a notification: a routine finished or failed, the gateway went down or came back,
a handoff is waiting for you, or a new check-up problem. The desktop app asks every half minute.

Orrery remembers what it last saw in ~/.hermes/orrery/state/_events.json, so each thing is announced once.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import List

from .info import routine_ok
from .info import config
from .paths import state_dir
from .util import read_json, write_json

DEFAULTS = {"routine_done": True, "routine_failed": True, "gateway": True, "handoffs": True, "health": True, "menubar": True,
            "budget": True, "away": True, "nexus": True,
            "quiet": {"on": False, "start": "22:00", "end": "07:00"}}
YOU = ("you", "me", "lucas", "user", "owner")


def prefs() -> dict:
    p = dict(DEFAULTS)
    p.update({k: v for k, v in (config().get("notifications") or {}).items() if k in DEFAULTS})
    p["quiet"] = dict(DEFAULTS["quiet"], **(p.get("quiet") or {}))
    return p


def save_prefs(body: dict) -> dict:
    from .info import save_config
    c = config()
    p = prefs()
    for k in DEFAULTS:
        if k in body and k != "quiet":
            p[k] = bool(body[k])
    q = body.get("quiet")
    if isinstance(q, dict):
        for k in ("start", "end"):
            if k in q and len(str(q[k])) == 5 and str(q[k])[2] == ":":
                p["quiet"][k] = str(q[k])
        if "on" in q:
            p["quiet"]["on"] = bool(q["on"])
    c["notifications"] = p
    save_config(c)
    return p


def quiet_now(p: dict, now: datetime) -> bool:
    q = p.get("quiet") or {}
    if not q.get("on"):
        return False
    hm = now.strftime("%H:%M")
    s, e = q.get("start", "22:00"), q.get("end", "07:00")
    return (s <= hm < e) if s <= e else (hm >= s or hm < e)


def _fmt_cost(c) -> str:
    try:
        return f" · ${float(c):.2f}" if c and float(c) >= 0.01 else ""
    except (TypeError, ValueError):
        return ""


def collect(first: bool = False) -> List[dict]:
    """New events since the last call. The very first call only records what's there (no flood of old news)."""
    from .info import gateway, handoffs, routines
    path = state_dir() / "_events.json"
    seen = read_json(path, default=None) or {}
    first = first or not seen
    p = prefs()
    events: List[dict] = []
    # routines
    runs = seen.get("runs", {})
    try:
        from .usage import costs
        spend = {(j["agent"], j["id"]): j for j in costs(2)["routines"]}
    except Exception:
        spend = {}
    for r in routines():
        key = f"{r.agent}/{r.id}"
        stamp = r.last_run.isoformat() if r.last_run else ""
        if stamp and runs.get(key) != stamp and not first:
            ok = routine_ok(r.last_status)
            j = spend.get((r.agent, r.id)) or {}
            if ok and p["routine_done"]:
                events.append({"kind": "routine_done", "title": f"{r.agent.title()} finished “{r.name}”",
                               "body": (f"{j.get('avg_tokens', 0):,} tokens a run" if j else "Routine finished") + _fmt_cost(j.get("avg_cost")),
                               "view": "routines"})
            elif not ok and p["routine_failed"]:
                events.append({"kind": "routine_failed", "title": f"{r.agent.title()}: “{r.name}” didn't finish",
                               "body": f"Result: {r.last_status}", "view": "routines"})
        if stamp:
            runs[key] = stamp
    # gateway
    try:
        g = gateway()
        was = seen.get("gateway")
        now_on = g.get("online")
        if now_on is not None and was is not None and now_on != was and p["gateway"] and not first:
            events.append({"kind": "gateway", "title": "Hermes gateway is back" if now_on else "Hermes gateway stopped",
                           "body": "Your agents are online again." if now_on else "Agents can't answer until it's restarted.",
                           "view": "health"})
        if now_on is not None:
            seen["gateway"] = now_on
    except Exception:
        pass
    # handoffs for you
    old = set(seen.get("handoffs", []))
    mine = []
    try:
        for h in handoffs():
            if h.status == "open" and h.receiver.lower() in YOU:
                mine.append(h.id)
                if h.id not in old and p["handoffs"] and not first:
                    events.append({"kind": "handoff", "title": f"{h.sender} handed you something", "body": h.title, "view": "handoffs"})
    except Exception:
        pass
    seen["handoffs"] = mine
    # check-ups (at most every 15 minutes)
    if time.time() - float(seen.get("checked", 0)) > 900:
        try:
            from .checkups import run
            probs = run(force=True)
            known = set(seen.get("problems", []))
            for pr in probs:
                if pr["id"] not in known and p["health"] and not first and pr["level"] == "error":
                    events.append({"kind": "health", "title": pr["title"], "body": pr["detail"][:180], "view": "health"})
            seen["problems"] = [pr["id"] for pr in probs]
            seen["checked"] = time.time()
        except Exception:
            pass
    seen["runs"] = runs
    write_json(path, seen)
    quiet = quiet_now(p, datetime.now())
    for ev in events:
        add(ev, quiet=quiet)
    if quiet:
        return []
    return events


# ---------- the event log (what the phone and the cursor-based poll read) ----------
LOG_KEEP = 200


def _log_path():
    return state_dir() / "events_log.json"


def add(ev: dict, quiet: bool = None) -> dict:
    """Append one event to the log. Budget, away and Nexus alerts come in through here too."""
    log = read_json(_log_path(), default=None) or {"seq": 0, "events": []}
    log["seq"] = int(log.get("seq", 0)) + 1
    if quiet is None:
        quiet = quiet_now(prefs(), datetime.now())
    e = dict(ev, seq=log["seq"], at=time.time(), quiet=bool(quiet))
    log["events"] = (log.get("events") or [])[-(LOG_KEEP - 1):] + [e]
    write_json(_log_path(), log)
    return e


def feed(since=None, include_quiet: bool = False) -> dict:
    """Events after `since` (a cursor from the last call). since=None gives only the cursor, not old news."""
    log = read_json(_log_path(), default=None) or {"seq": 0, "events": []}
    seq = int(log.get("seq", 0))
    if since is None or since > seq:
        return {"events": [], "cursor": seq}
    evs = [e for e in log.get("events") or [] if int(e.get("seq", 0)) > since and (include_quiet or not e.get("quiet"))]
    return {"events": evs, "cursor": seq}


def recent(n: int = 30) -> list:
    log = read_json(_log_path(), default=None) or {"events": []}
    return list(reversed((log.get("events") or [])[-n:]))
