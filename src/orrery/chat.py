"""Talk to an agent from Orrery. Each message runs `hermes -p AGENT -z "…"` (Hermes' one-shot mode) and
continues the same Hermes session, so the agent remembers the conversation.

Note: Hermes' one-shot mode doesn't stop to ask before running commands, like a script would.
The conversation is kept on this computer in ~/.hermes/orrery/chats/AGENT.json.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from typing import List

from .agents import find
from .paths import orrery_home
from .util import find_exe, read_json, write_json

MAX_KEEP = 80
TIMEOUT = 600


def _file(agent: str):
    d = orrery_home() / "chats"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{agent}.json"


def history(agent: str) -> dict:
    a = find(agent)
    if not a:
        raise ValueError("no such agent")
    h = read_json(_file(a.name), default=None) or {}
    return {"agent": a.name, "session": h.get("session"), "messages": h.get("messages", [])}


def clear(agent: str) -> None:
    a = find(agent)
    if a and _file(a.name).exists():
        _file(a.name).unlink()


def send(agent: str, text: str) -> dict:
    a = find(agent)
    if not a:
        raise ValueError("no such agent")
    text = str(text or "").strip()
    if not text:
        raise ValueError("Type a message first")
    if len(text) > 8000:
        raise ValueError("That message is too long")
    exe = find_exe("hermes")
    if not exe:
        raise RuntimeError("Couldn't find the hermes command")
    lk = _busy(a.name)                          # 1.1.2: one message at a time per agent (desktop, phone and terminal)
    try:
        return _send(a, text, exe)
    finally:
        _free(lk)


def _busy(name: str):
    (orrery_home() / "chats").mkdir(parents=True, exist_ok=True)
    f = open(orrery_home() / "chats" / f".{name}.lock", "a+")
    try:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except ImportError:
        pass
    except OSError:
        f.close()
        raise ValueError(f"{name.capitalize()} is still answering your last message. Wait for it, then send this one.")
    return f


def _free(f) -> None:
    try:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_UN)
    except (ImportError, OSError):
        pass
    f.close()


def _send(a, text: str, exe: str) -> dict:
    h = history(a.name)
    msgs: List[dict] = h["messages"]
    msgs.append({"role": "you", "text": text, "at": time.time()})
    fd, usage = tempfile.mkstemp(prefix="orrery-chat-", suffix=".json")
    os.close(fd)
    cmd = [exe] + ([] if a.is_default else ["-p", a.name]) + ["-z", text, "--usage-file", usage]
    if h.get("session"):
        cmd += ["--resume", h["session"]]
    started = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
        reply = (r.stdout or "").strip()
        info = read_json(__import__("pathlib").Path(usage), default={}) or {}
        ok = r.returncode == 0 and bool(reply)
        if not ok:
            err = [l for l in (r.stderr or "").strip().splitlines() if l.strip()]
            reply = reply or ("The agent didn't answer" + (f": {err[-1][:200]}" if err else ""))
    except subprocess.TimeoutExpired:
        ok, reply, info = False, "The agent took longer than 10 minutes, so Orrery stopped waiting.", {}
    finally:
        try:
            os.unlink(usage)
        except OSError:
            pass
    tokens = int(info.get("input_tokens") or 0) + int(info.get("output_tokens") or 0)
    cost = info.get("estimated_cost_usd") or info.get("cost_usd") or info.get("estimated_cost")
    msgs.append({"role": "agent", "text": reply[:40000], "at": time.time(), "ok": ok, "seconds": round(time.time() - started),
                 "tokens": tokens or None, "cost": cost})
    session = info.get("session_id") or h.get("session")
    write_json(_file(a.name), {"session": session, "messages": msgs[-MAX_KEEP:]})
    return {"agent": a.name, "session": session, "messages": msgs[-MAX_KEEP:]}
