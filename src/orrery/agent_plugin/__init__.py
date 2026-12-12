"""orrery-agent: the agent side of Orrery.

- `orrery_status` tool: the agent says what it's working on ("Reviewing PR #42").
- While the agent uses tools, a short automatic task is shown ("Searching the web").
- When the run ends, the task clears and Orrery falls back to the custom status or defaults.

Writes only <hermes root>/orrery/state/<profile>.json. Self-contained: does not
need the orrery package installed in Hermes's environment.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

FRIENDLY = {
    "web_search": "Searching the web", "web_fetch": "Reading a web page", "browser": "Browsing",
    "terminal": "Running a command", "shell": "Running a command", "execute_code": "Running code",
    "read_file": "Reading files", "search_files": "Searching files", "write_file": "Writing files",
    "patch": "Editing files", "edit_file": "Editing files", "delegate_task": "Handing off a task",
    "memory": "Checking memory", "fact_store": "Checking memory", "session_search": "Looking back at chats",
    "image_generate": "Making an image", "send_message": "Sending a message", "cronjob": "Scheduling a routine",
}
_last = {"t": 0.0, "text": None}


def _root() -> Path:
    for var in ("HERMES_ROOT",):
        if os.environ.get(var):
            return Path(os.environ[var]).expanduser()
    h = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))).expanduser()
    return h.parent.parent if h.parent.name == "profiles" else h


def _write(profile: str, text, source: str) -> None:
    d = _root() / "orrery" / "state"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{profile.lower()}.json"
    data = {"task": (" ".join(str(text).split())[:128] if text else None), "at": time.time(), "source": source}
    fd, tmp = tempfile.mkstemp(dir=str(d), prefix=f".{p.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, p)


def _current_source(profile: str) -> str:
    try:
        return json.loads((_root() / "orrery" / "state" / f"{profile.lower()}.json").read_text(encoding="utf-8")).get("source", "")
    except Exception:
        return ""


def register(ctx):
    profile = getattr(ctx, "profile_name", None) or os.environ.get("HERMES_PROFILE") or "default"

    def set_status(args=None, **kw):
        args = args or {}
        text = str(args.get("text", "")).strip()
        if args.get("clear") or not text:
            _write(profile, None, "agent")
            return json.dumps({"ok": True, "status": "cleared"})
        _write(profile, text, "agent")
        return json.dumps({"ok": True, "status": text[:128]})

    ctx.register_tool(
        "orrery_status", "orrery",
        {"name": "orrery_status",
         "description": "Show what you're working on right now as your live status (Discord/Telegram). "
                        "Keep it short, like 'Reviewing the release notes'. Call with clear=true when done.",
         "parameters": {"type": "object",
                        "properties": {"text": {"type": "string", "description": "Short status, under 100 characters"},
                                       "clear": {"type": "boolean", "description": "Clear your live status"}},
                        "required": []}},
        set_status)

    def on_tool(**kw):
        name = kw.get("tool_name") or kw.get("name") or kw.get("tool") or ""
        if name == "orrery_status":
            return None
        text = FRIENDLY.get(name)
        if not text:
            return None
        if _current_source(profile) == "agent" and time.time() - _last["t"] < 600:
            return None                     # the agent set its own status recently; don't overwrite it
        if text != _last["text"] or time.time() - _last["t"] > 60:
            _write(profile, text, "auto")
            _last.update(t=time.time(), text=text)
        return None

    def on_end(**kw):
        if _current_source(profile) in ("auto", "agent"):
            _write(profile, None, "auto")
        _last.update(t=0.0, text=None)
        return None

    for hook, fn in (("pre_tool_call", on_tool), ("on_session_end", on_end), ("agent_loop_stopped", on_end)):
        try:
            ctx.register_hook(hook, fn)
        except Exception:
            pass
