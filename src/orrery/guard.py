"""Guards that run on their own: a daily spending limit (budget), Away mode (pause every routine and
bring back only what it paused), and Nexus usage alerts. tick() runs from the Orrery service about once a minute.

What Orrery paused is remembered in state/guard.json, so it never resumes a routine you had paused yourself."""
from __future__ import annotations

import time
from datetime import datetime
from typing import Dict, List, Optional

from .agents import find
from .info import config, routine_action, routines, save_config
from .paths import state_dir
from .util import read_json, write_json

BUDGET = {"on": False, "team": 0.0, "agents": {}, "warn_at": 80, "pause": True}
AWAY = {"status": "Away", "set_status": True, "schedule": {"on": False, "start": "23:00", "end": "07:00"}}
NEXUS = {"on": False, "messages": 0, "voice_minutes": 0, "axiom_minutes": 0}


def _state() -> dict:
    return read_json(state_dir() / "guard.json", default=None) or {}


def _save_state(s: dict) -> None:
    write_json(state_dir() / "guard.json", s)


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _num(v, lo=0.0, hi=1e6) -> float:
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return 0.0


def _emit(kind: str, title: str, body: str, view: str) -> None:
    from .events import add, prefs
    if prefs().get(kind.split("_")[0], True):
        add({"kind": kind, "title": title, "body": body, "view": view})


# ---------- pausing that remembers ----------
def _pause_all(names: Optional[List[str]] = None) -> Dict[str, List[str]]:
    done: Dict[str, List[str]] = {}
    for r in routines():
        if r.enabled and (names is None or r.agent in names):
            a = find(r.agent)
            if a and routine_action(a, r.id, "pause")[0]:
                done.setdefault(r.agent, []).append(r.id)
    return done


def _resume(paused: Dict[str, List[str]], keep: Optional[Dict[str, List[str]]] = None) -> int:
    """Resume what we paused, except routines another guard still holds."""
    keep = keep or {}
    n = 0
    for agent, ids in (paused or {}).items():
        a = find(agent)
        for i in ids:
            if a and i not in keep.get(agent, []) and routine_action(a, i, "resume")[0]:
                n += 1
    return n


def _merge(*maps) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for m in maps:
        for k, v in (m or {}).items():
            out.setdefault(k, [])
            out[k] += [x for x in v if x not in out[k]]
    return out


# ---------- budget ----------
def budget_settings() -> dict:
    b = dict(BUDGET, **(config().get("budget") or {}))
    b["agents"] = {k: _num(v) for k, v in (b.get("agents") or {}).items() if _num(v) > 0}
    return b


def budget() -> dict:
    from .usage import summary
    b = budget_settings()
    st = _state()
    per = (summary().get("agents") or {})
    spend = {k: round(v.get("cost_today") or 0, 4) for k, v in per.items()}
    team = round(sum(spend.values()), 4)
    paused = st.get("budget_paused") or {} if st.get("budget_day") == _today() else {}
    return dict(b, spend=spend, team_spend=team, paused=paused,
                over=sorted(paused) or [], day=_today())


def save_budget(body: dict) -> dict:
    c = config()
    b = budget_settings()
    if "on" in body: b["on"] = bool(body["on"])
    if "pause" in body: b["pause"] = bool(body["pause"])
    if "team" in body: b["team"] = round(_num(body["team"], 0, 10000), 2)
    if "warn_at" in body: b["warn_at"] = int(_num(body["warn_at"], 10, 100))
    if isinstance(body.get("agents"), dict):
        b["agents"] = {k: round(_num(v, 0, 10000), 2) for k, v in body["agents"].items() if find(k) and _num(v) > 0}
    c["budget"] = b
    save_config(c)
    return budget()


def budget_resume() -> int:
    st = _state()
    n = _resume(st.get("budget_paused") or {}, keep=(st.get("away") or {}).get("paused"))
    st["budget_paused"] = {}
    st["budget_released"] = _today()
    _save_state(st)
    return n


def _budget_tick(st: dict) -> None:
    b = budget()
    day = _today()
    if st.get("budget_day") != day:                     # a new day: give back yesterday's pauses
        if st.get("budget_paused"):
            n = _resume(st["budget_paused"], keep=(st.get("away") or {}).get("paused"))
            if n:
                _emit("budget_reset", "New day, budget reset", f"{n} routine(s) are running again.", "usage")
        st.update(budget_day=day, budget_paused={}, budget_warned=[], budget_released=None)
    if not b["on"]:
        return
    warned = set(st.get("budget_warned") or [])
    checks = []
    if b["team"] > 0:
        checks.append(("team", "Your team", b["team_spend"], b["team"], None))
    for name, lim in b["agents"].items():
        checks.append((name, name.title(), b["spend"].get(name, 0), lim, [name]))
    for key, label, spent, lim, names in checks:
        pct = spent / lim * 100 if lim else 0
        if pct >= b["warn_at"] and f"w:{key}" not in warned and pct < 100:
            warned.add(f"w:{key}")
            _emit("budget_warn", f"{label} has used {pct:.0f}% of today's budget", f"${spent:.2f} of ${lim:.2f}", "usage")
        if pct >= 100 and f"o:{key}" not in warned:
            warned.add(f"o:{key}")
            body = f"${spent:.2f} of ${lim:.2f} today."
            if b["pause"] and st.get("budget_released") != day:
                got = _pause_all(names)
                st["budget_paused"] = _merge(st.get("budget_paused"), got)
                n = sum(len(v) for v in got.values())
                body += f" Paused {n} routine(s) until tomorrow." if n else ""
            _emit("budget_over", f"{label} went over today's budget", body, "usage")
    st["budget_warned"] = sorted(warned)


# ---------- away ----------
def away() -> dict:
    a = dict(AWAY, **(config().get("away") or {}))
    a["schedule"] = dict(AWAY["schedule"], **(a.get("schedule") or {}))
    s = (_state().get("away") or {})
    return dict(a, on=bool(s.get("on")), since=s.get("since"), by=s.get("by"),
                paused=s.get("paused") or {}, count=sum(len(v) for v in (s.get("paused") or {}).values()))


def save_away(body: dict) -> dict:
    c = config()
    a = dict(AWAY, **(c.get("away") or {}))
    if "status" in body: a["status"] = str(body["status"])[:80] or "Away"
    if "set_status" in body: a["set_status"] = bool(body["set_status"])
    sch = body.get("schedule")
    if isinstance(sch, dict):
        cur = dict(AWAY["schedule"], **(a.get("schedule") or {}))
        if "on" in sch: cur["on"] = bool(sch["on"])
        for k in ("start", "end"):
            v = str(sch.get(k, ""))
            if len(v) == 5 and v[2] == ":" and v.replace(":", "").isdigit():
                cur[k] = v
        a["schedule"] = cur
    c["away"] = a
    save_config(c)
    if "on" in body:
        set_away(bool(body["on"]))
    return away()


def set_away(on: bool, by: str = "you") -> dict:
    st = _state()
    cur = st.get("away") or {}
    a = away()
    if on and not cur.get("on"):
        paused = _pause_all()
        st["away"] = {"on": True, "since": time.time(), "by": by, "paused": paused}
        n = sum(len(v) for v in paused.values())
        if a["set_status"]:
            _statuses(a["status"])
        _emit("away_on", "Away mode is on", f"Paused {n} routine(s)." + (" Agents show “" + a["status"] + "”." if a["set_status"] else ""), "system")
    elif not on and cur.get("on"):
        if by != "schedule":
            st["away_skip"] = _today()      # you came back early: the schedule leaves it off today
        n = _resume(cur.get("paused") or {}, keep=st.get("budget_paused"))
        st["away"] = {"on": False}
        if a["set_status"]:
            _statuses(None)
        _emit("away_off", "Welcome back", f"{n} routine(s) are running again.", "system")
    _save_state(st)
    return away()


def _statuses(text: Optional[str]) -> None:
    from . import store
    from .agents import discover
    for ag in discover():
        try:
            if text:
                store.set_custom(ag.name, text, None)
            else:
                cur = store.resolve(ag.name)
                if cur.kind == "custom" and cur.text == away()["status"]:
                    store.clear_custom(ag.name)
        except Exception:  # noqa: BLE001
            pass


def _in_window(start: str, end: str, now: datetime) -> bool:
    hm = now.strftime("%H:%M")
    return (start <= hm < end) if start <= end else (hm >= start or hm < end)


def _away_tick(st: dict) -> None:
    a = away()
    sch = a["schedule"]
    if not sch.get("on"):
        return
    inside = _in_window(sch["start"], sch["end"], datetime.now())
    if inside and not a["on"] and st.get("away_skip") != _today():
        set_away(True, by="schedule")
    elif not inside and a["on"] and a.get("by") == "schedule":
        set_away(False, by="schedule")


# ---------- Nexus usage alerts ----------
def nexus_settings() -> dict:
    return dict(NEXUS, **(config().get("nexus_alerts") or {}))


def save_nexus(body: dict) -> dict:
    c = config()
    n = nexus_settings()
    if "on" in body: n["on"] = bool(body["on"])
    for k in ("messages", "voice_minutes", "axiom_minutes"):
        if k in body:
            n[k] = int(_num(body[k], 0, 100000))
    c["nexus_alerts"] = n
    save_config(c)
    return n


def _nexus_tick(st: dict) -> None:
    n = nexus_settings()
    if not n["on"] or time.time() - float(st.get("nexus_at", 0)) < 600:
        return
    st["nexus_at"] = time.time()
    from .account import nexus_usage
    try:
        u = nexus_usage()
    except Exception:  # noqa: BLE001
        return
    if not u.get("signed_in"):
        return
    t = u.get("today") or {}
    sent = st.get("nexus_sent") or {}
    if sent.get("day") != _today():
        sent = {"day": _today()}
    for key, val, label, unit in (("messages", t.get("messages", 0), "messages", ""),
                                  ("voice_minutes", (t.get("voice_s") or 0) / 60, "voice", " min"),
                                  ("axiom_minutes", (t.get("axiom_s") or 0) / 60, "Axiom", " min")):
        lim = n.get(key) or 0
        if lim and val >= lim and not sent.get(key):
            sent[key] = True
            _emit("nexus_alert", f"Nexus: {label} passed your limit", f"{val:.0f}{unit} today (limit {lim}{unit}).", "usage")
    st["nexus_sent"] = sent


# ---------- tick ----------
def tick(force: bool = False) -> None:
    st = _state()
    if not force and time.time() - float(st.get("tick", 0)) < 55:
        return
    st["tick"] = time.time()
    _save_state(st)
    try:
        from .chains import tick as chain_tick
        chain_tick()
    except Exception:  # noqa: BLE001
        pass
    try:
        from .snapshots import daily
        daily()
    except Exception:  # noqa: BLE001
        pass
    for f in (_away_tick, _budget_tick, _nexus_tick):
        st = _state()
        try:
            f(st)
        except Exception:  # noqa: BLE001
            pass
        if f is not _away_tick:      # set_away saves its own state
            _save_state(st)
