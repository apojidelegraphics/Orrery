"""Routine dependencies: "after Boggs' System check → run Caesar's Morning headlines".

Orrery watches Hermes' run log (each profile's cron/executions.db). When the first routine finishes, it starts
the second with `hermes cron run` if the rule's condition holds (it worked / it failed / always).
The second routine's own schedule is paused while the rule exists, so it only runs after the first one;
deleting the rule gives its schedule back (only if Orrery paused it)."""
from __future__ import annotations

import secrets
import threading
import time
from datetime import datetime
from typing import List, Optional

from .agents import find
from .info import config, hermes_cmd, routine_action, routines, save_config
from .paths import state_dir
from .sqlsnap import snapshot
from .util import read_json, write_json

WHEN = {"ok": "if it worked", "failed": "if it failed", "always": "whatever happened"}
_LOCK = threading.Lock()


def _ts(v) -> float:
    try:
        return datetime.fromisoformat(str(v)).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _last_run(agent: str, job: str) -> Optional[dict]:
    a = find(agent)
    if not a:
        return None
    with snapshot(a.home / "cron" / "executions.db") as con:
        if con is None:
            return None
        try:
            r = con.execute("SELECT status, started_at, finished_at FROM executions WHERE job_id = ? AND finished_at IS NOT NULL "
                            "AND status IN ('completed','failed','missed','unknown','cancelled') ORDER BY finished_at DESC LIMIT 1",
                            (job,)).fetchone()
        except Exception:  # noqa: BLE001
            return None
    return {"status": r[0], "started": _ts(r[1]), "finished": _ts(r[2])} if r else None


def _names():
    return {(r.agent, r.id): r for r in routines()}


def chains() -> List[dict]:
    c = config().get("chains")
    items = c if isinstance(c, list) else []
    names = _names()
    log = log_items()
    out = []
    for x in items:
        p, ch = names.get((x["after"]["agent"], x["after"]["job"])), names.get((x["then"]["agent"], x["then"]["job"]))
        last = next((l for l in reversed(log) if l.get("chain") == x["id"]), None)
        out.append({**x, "after_name": p.name if p else x["after"]["job"], "then_name": ch.name if ch else x["then"]["job"],
                    "when_label": WHEN.get(x.get("when"), x.get("when")), "missing": not (p and ch), "last": last})
    return out


def _save(items: List[dict]) -> None:
    c = config()
    c["chains"] = [{k: v for k, v in x.items() if k in ("id", "after", "then", "when", "held", "seen")} for x in items]
    save_config(c)


def add(after_agent: str, after_job: str, then_agent: str, then_job: str, when: str = "ok") -> dict:
    if when not in WHEN:
        raise ValueError("when must be ok, failed or always")
    names = _names()
    if (after_agent, after_job) not in names or (then_agent, then_job) not in names:
        raise ValueError("no such routine")
    if (after_agent, after_job) == (then_agent, then_job):
        raise ValueError("a routine can't follow itself")
    items = [x for x in (config().get("chains") or [])]
    # no loops: walking forward from the new child must never reach the new parent
    nxt, seen = [(then_agent, then_job)], set()
    while nxt:
        cur = nxt.pop()
        if cur == (after_agent, after_job):
            raise ValueError("that would make a loop")
        if cur in seen:
            continue
        seen.add(cur)
        nxt += [(x["then"]["agent"], x["then"]["job"]) for x in items if (x["after"]["agent"], x["after"]["job"]) == cur]
    child = names[(then_agent, then_job)]
    held = False
    if child.enabled and not any((x["then"]["agent"], x["then"]["job"]) == (then_agent, then_job) and x.get("held") for x in items):
        held = routine_action(find(then_agent), then_job, "pause")[0]
    last = _last_run(after_agent, after_job)
    x = {"id": "c" + secrets.token_hex(4), "after": {"agent": after_agent, "job": after_job},
         "then": {"agent": then_agent, "job": then_job}, "when": when, "held": held, "seen": last["finished"] if last else 0}
    items.append(x)
    _save(items)
    return x


def remove(cid: str) -> bool:
    items = [x for x in (config().get("chains") or [])]
    x = next((i for i in items if i["id"] == cid), None)
    if not x:
        raise ValueError("no such rule")
    items.remove(x)
    still = any((i["then"]["agent"], i["then"]["job"]) == (x["then"]["agent"], x["then"]["job"]) for i in items)
    if x.get("held") and not still:
        routine_action(find(x["then"]["agent"]), x["then"]["job"], "resume")
    _save(items)
    return True


def log_items() -> List[dict]:
    return (read_json(state_dir() / "chain_log.json", default=None) or [])[-200:]


def _log(entry: dict) -> None:
    with _LOCK:
        items = log_items()
        items.append(entry)
        write_json(state_dir() / "chain_log.json", items[-200:])


def _start(x: dict, parent: dict) -> None:
    a = find(x["then"]["agent"])
    entry = {"chain": x["id"], "at": time.time(), "after": x["after"], "then": x["then"], "parent_status": parent["status"]}
    if not a:
        _log({**entry, "result": "agent not found"})
        return
    ok, msg = hermes_cmd(a, "cron", "run", x["then"]["job"], timeout=1800)
    if not ok and "pause" in msg.lower():          # Hermes won't run a paused job by hand: resume, run, pause again
        routine_action(a, x["then"]["job"], "resume")
        try:
            ok, msg = hermes_cmd(a, "cron", "run", x["then"]["job"], timeout=1800)
        finally:
            routine_action(a, x["then"]["job"], "pause")
    _log({**entry, "result": "started" if ok else f"didn't start: {msg}", "ok": ok})
    from .events import add as ev
    if not ok:
        ev({"kind": "routine_failed", "title": f"Chain didn't start {x['then']['agent'].title()}'s routine", "body": msg[:180], "view": "routines"})


def tick() -> int:
    """Check every rule once. Returns how many routines it started."""
    items = [x for x in (config().get("chains") or [])]
    started, changed = 0, False
    for x in items:
        last = _last_run(x["after"]["agent"], x["after"]["job"])
        if not last or last["finished"] <= float(x.get("seen") or 0):
            continue
        x["seen"], changed = last["finished"], True
        worked = last["status"] == "completed"
        go = x["when"] == "always" or (x["when"] == "ok" and worked) or (x["when"] == "failed" and not worked)
        if go:
            threading.Thread(target=_start, args=(dict(x), last), daemon=True).start()   # `cron run` waits for the run
            started += 1
        else:
            _log({"chain": x["id"], "at": time.time(), "after": x["after"], "then": x["then"], "parent_status": last["status"],
                  "result": "skipped (" + ("it worked" if worked else "it didn't work") + ")"})
    if changed:
        _save(items)
    return started


def started_by(agent: str, job: str) -> List[float]:
    """When a chain started this routine (for run history)."""
    return [l["at"] for l in log_items() if l.get("then") == {"agent": agent, "job": job} and l.get("ok")]
