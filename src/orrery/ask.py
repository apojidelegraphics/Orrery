"""Ask Orrery: questions about your setup ("why did Effie's brief fail?", "who spent the most this week?"),
answered by one of your Hermes agents in one-shot mode. Orrery packs a summary of what it knows (costs,
routine runs and errors, check-ups, health scores, budget, logs) into the question, so the agent answers from
real data. No new key: it uses your Hermes plan. Never includes tokens, .env files, personas or chats."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from datetime import datetime
from typing import List

from .agents import discover, find
from .info import config, routine_ok, routines, save_config, status_words
from .paths import state_dir
from .util import find_exe, read_json, write_json

TIMEOUT = 300
RULES = ("You are answering a question inside Orrery, Lucas's dashboard for his Hermes agents. Answer ONLY from the "
         "Orrery data below; if it doesn't say, say what's missing and how to find out in Orrery. Be short and plain: "
         "lead with the answer, then at most 4 bullets. Do not run commands, change files, message anyone or call tools. "
         "Never repeat secrets.")


def agent() -> str:
    a = config().get("ask_agent")
    names = [x.name for x in discover()]
    if a in names:
        return a
    for pref in ("haymitch",):
        if pref in names:
            return pref
    return names[0] if names else ""


def set_agent(name: str) -> str:
    if not find(name):
        raise ValueError("no such agent")
    c = config()
    c["ask_agent"] = find(name).name
    save_config(c)
    return c["ask_agent"]


def context() -> str:
    """Everything the answer may use, as compact text."""
    from .usage import costs, summary
    lines: List[str] = [f"Now: {datetime.now():%a %b %d %Y %H:%M}"]
    try:
        u = summary()
        lines.append(f"Tokens today {u['today']:,}, this week {u['week']:,}, cost today ${u['cost_today']:.2f}.")
        for n, v in sorted(u["agents"].items(), key=lambda kv: -kv[1]["cost_week"]):
            lines.append(f"- {n}: today {v['today']:,} tokens ${v['cost_today']:.2f}; week {v['week']:,} tokens ${v['cost_week']:.2f}; model {v.get('model') or '?'}")
    except Exception:  # noqa: BLE001
        pass
    try:
        c = costs(7)
        lines.append(f"Last 7 days ${c['total']['cost']:.2f} ({c['total']['tokens']:,} tokens); week before ${c['total']['prev_cost']:.2f}.")
        for j in c["routines"][:12]:
            lines.append(f"- routine {j['agent']}/{j['name']}: {j['runs']} runs, ${j['cost']:.2f}, {j['avg_tokens']:,} tokens a run")
    except Exception:  # noqa: BLE001
        pass
    lines.append("Routines:")
    from .history import runs
    for r in routines():
        lines.append(f"- {r.agent}/{r.name} ({r.schedule}) {'on' if r.enabled else 'paused'}; last: {status_words(r.last_status) or 'never'}"
                     + (f" at {r.last_run:%a %H:%M}" if r.last_run else "") + (f"; next {r.next_run:%a %H:%M}" if r.next_run else ""))
        if not routine_ok(r.last_status) or r.enabled:
            try:
                h = runs(r.agent, r.id, 6)
                bad = [x for x in h["runs"] if x["status"] not in ("completed",)]
                for x in bad[:2]:
                    lines.append(f"    {x['status']} {str(x['started'] or x['finished'])[:16]}: {(x['error'] or '')[:160]}")
            except Exception:  # noqa: BLE001
                pass
    try:
        from .healthscore import scores
        lines.append("Health scores: " + "; ".join(f"{n} {v['score']} ({', '.join(v['why'])})" for n, v in scores().items()))
    except Exception:  # noqa: BLE001
        pass
    try:
        from .checkups import run
        for p in run()[:8]:
            lines.append(f"Check-up [{p['level']}]: {p['title']}: {p['detail'][:200]}")
    except Exception:  # noqa: BLE001
        pass
    try:
        from .guard import away, budget
        b, a = budget(), away()
        lines.append(f"Budget {'on' if b['on'] else 'off'}: team ${b['team_spend']:.2f} of {b['team'] or 'no limit'}; paused {b['paused'] or 'nothing'}. Away mode {'ON' if a['on'] else 'off'}.")
    except Exception:  # noqa: BLE001
        pass
    try:
        from .info import gateway
        g = gateway()
        lines.append(f"Gateway {'online' if g.get('online') else 'offline'} ({g.get('detail')}).")
    except Exception:  # noqa: BLE001
        pass
    try:
        from .logs import read
        errs = read("errors", None, "ERROR", None, 40).get("lines", [])[-15:]
        if errs:
            lines.append("Latest errors in Hermes' log:")
            lines += ["  " + l[:220] for l in errs]
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(lines)[:24000]


def _hist_path():
    return state_dir() / "ask.json"


def history() -> dict:
    return {"agent": agent(), "items": (read_json(_hist_path(), default=None) or [])[-30:]}


def ask(question: str) -> dict:
    q = str(question or "").strip()
    if not q:
        raise ValueError("Type a question first")
    if len(q) > 2000:
        raise ValueError("That question is too long")
    name = agent()
    a = find(name)
    exe = find_exe("hermes")
    if not a or not exe:
        raise ValueError("Ask Orrery needs Hermes and at least one agent")
    prompt = f"{RULES}\n\n--- Orrery data ---\n{context()}\n--- end ---\n\nLucas asks: {q}"
    fd, usage = tempfile.mkstemp(prefix="orrery-ask-", suffix=".json")
    os.close(fd)
    started = time.time()
    try:
        r = subprocess.run([exe] + ([] if a.is_default else ["-p", a.name]) + ["-z", prompt, "--usage-file", usage],
                           capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
        answer = (r.stdout or "").strip()
        ok = r.returncode == 0 and bool(answer)
        if not ok:
            err = [l for l in (r.stderr or "").splitlines() if l.strip()]
            answer = answer or ("No answer" + (f": {err[-1][:200]}" if err else ""))
        info = read_json(__import__("pathlib").Path(usage), default={}) or {}
    except subprocess.TimeoutExpired:
        ok, answer, info = False, "It took longer than 5 minutes, so Orrery stopped waiting.", {}
    finally:
        try:
            os.unlink(usage)
        except OSError:
            pass
    item = {"q": q, "a": answer[:20000], "ok": ok, "agent": a.name, "at": time.time(), "seconds": round(time.time() - started),
            "tokens": (int(info.get("input_tokens") or 0) + int(info.get("output_tokens") or 0)) or None,
            "cost": info.get("estimated_cost_usd") or info.get("cost_usd")}
    items = (read_json(_hist_path(), default=None) or []) + [item]
    write_json(_hist_path(), items[-30:])
    return {"agent": a.name, "items": items[-30:]}


def clear() -> None:
    write_json(_hist_path(), [])
