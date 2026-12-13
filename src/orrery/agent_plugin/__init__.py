"""orrery-agent: the agent side of Orrery.

- `orrery_status` tool: the agent says what it's working on ("Reviewing PR #42").
- While the agent uses tools, a short automatic task is shown ("Searching the web").
- When the run ends, the task clears and Orrery falls back to the custom status or defaults.

- Presence bridge: shows the status Orrery picked (text + online/idle) through the agent's
  own Discord connection inside Hermes, so there is one bot session and Discord's idle
  moon works. Orrery's daemon only opens its own connection when this bridge isn't running.

Writes only <hermes root>/orrery/state/<profile>*.json. Reads the bot token from the
profile's .env in memory only, to recognise its own Discord connection; never logs it.
Self-contained: does not need the orrery package installed in Hermes's environment.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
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


def _write_json(name: str, data: dict) -> None:
    d = _root() / "orrery" / "state"
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    fd, tmp = tempfile.mkstemp(dir=str(d), prefix=f".{p.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, p)


# ---------- presence bridge ----------
_BRIDGES: dict = {}
FRESH = 90


def _profile_home(profile: str) -> Path:
    root = _root()
    p = root / "profiles" / profile
    return p if p.is_dir() else root


def _profile_token(profile: str):
    """The profile's Discord bot token, read into memory only to recognise its connection. Never logged."""
    try:
        for line in (_profile_home(profile) / ".env").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:].strip()
            if line.startswith("DISCORD_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    except OSError:
        pass
    return None


def _wanted(profile: str):
    """(text, presence) the Orrery daemon picked for this agent, if its heartbeat is fresh."""
    try:
        b = json.loads((_root() / "orrery" / "daemon.json").read_text(encoding="utf-8"))
    except Exception:
        return None
    if time.time() - float(b.get("at", 0) or 0) > FRESH:
        return None
    a = (b.get("agents") or {}).get(profile.lower())
    return (a.get("text") or "", a.get("presence") or "online") if a else None


class _Bridge(threading.Thread):
    def __init__(self, profile: str):
        super().__init__(daemon=True, name=f"orrery-presence-{profile}")
        self.profile = profile

    def _find(self):
        import gc
        import discord
        tok = _profile_token(self.profile)
        if not tok:
            return None
        try:
            for o in gc.get_objects():
                try:
                    if isinstance(o, discord.Client) and not o.is_closed() and getattr(getattr(o, "http", None), "token", None) == tok:
                        return o
                except Exception:
                    continue
        finally:
            del tok
        return None

    def run(self):
        import sys
        time.sleep(15)                      # let the gateway connect first
        if sys.modules.get("discord") is None:   # not the gateway (a terminal chat or a routine): nothing to do
            return
        while True:
            self.step()
            time.sleep(15)

    client = None
    last = None
    pushed = 0.0
    err = None

    def step(self):
        import asyncio
        import sys
        discord = sys.modules.get("discord")
        if discord is None:
            return
        try:
            if self.client is None or self.client.is_closed():
                self.client, self.last = self._find(), None
            ready = bool(self.client is not None and self.client.is_ready())
            want = _wanted(self.profile)
            if ready and want and (want != self.last or time.time() - self.pushed > 600):
                text, pres = want
                try:
                    status = discord.Status(pres)
                except ValueError:
                    status = discord.Status.online
                act = discord.CustomActivity(name=text) if text else None
                fut = asyncio.run_coroutine_threadsafe(self.client.change_presence(activity=act, status=status), self.client.loop)
                fut.result(timeout=15)
                self.last, self.pushed, self.err = want, time.time(), None
            if self.client is not None:     # only the process that owns this bot's connection reports
                _write_json(f"{self.profile.lower()}.bridge.json",
                            {"at": time.time(), "ready": ready, "shown": list(self.last) if self.last else None, "error": self.err})
        except Exception as e:              # never break the agent; remember the kind of problem only
            self.err = type(e).__name__
            self.client = None


# ---------- hub: things only Hermes itself can see (one thread per Hermes process) ----------
_HUB = {"started": False}
LIMITS_EVERY = 300


def _limits_doc():
    """Plan limits through Hermes' own account code (the same numbers `/usage` shows in a chat)."""
    out = None
    try:
        from agent.account_usage_nous import _fetch_portal_account, build_nous_credits_snapshot
        from hermes_cli.subcommands.usage import usage_snapshot_document
        info = None
        for stored in (True, False):
            try:
                info = _fetch_portal_account(20, stored_token_only=stored)
                if info is not None and getattr(info, "logged_in", False):
                    break
            except Exception:
                info = None
        snap = build_nous_credits_snapshot(info, cta=False) if info is not None else None
        if snap is not None:
            out = usage_snapshot_document(snap)
            acc = getattr(info, "paid_service_access_info", None)
            cap = getattr(acc, "member_spend_cap_usd", None) if acc is not None else None
            if cap is not None:
                out["spend_cap"] = {"cap": cap, "spent": getattr(acc, "member_spend_usd", None)}
    except Exception:
        out = None
    if out is None:
        try:                                # other providers: the same thing `hermes usage` prints
            from agent.account_usage import fetch_account_usage
            from hermes_cli.runtime_provider import resolve_requested_provider
            from hermes_cli.subcommands.usage import usage_snapshot_document
            snap = fetch_account_usage(resolve_requested_provider(None))
            out = usage_snapshot_document(snap) if snap is not None else None
        except Exception:
            out = None
    return out


def _hub_loop():
    import sys
    time.sleep(10)
    try:
        import psutil
        started = psutil.Process().create_time()
    except Exception:
        started = time.time()
    last_limits = 0.0
    while True:
        try:
            if "gateway.run" in sys.modules:        # this is the running gateway
                _write_json("_gateway.json", {"at": time.time(), "pid": os.getpid(), "started": started})
            lim = _root() / "orrery" / "state" / "_plan_limits.json"
            age = time.time() - lim.stat().st_mtime if lim.exists() else 1e9
            if age > LIMITS_EVERY and time.time() - last_limits > LIMITS_EVERY:
                last_limits = time.time()
                doc = _limits_doc()
                if doc:
                    doc["_at"] = time.time()
                    _write_json("_plan_limits.json", json.loads(json.dumps(doc, default=str)))
        except Exception:
            pass
        time.sleep(60)


def _start_hub() -> None:
    if _HUB["started"] or os.environ.get("ORRERY_NO_BRIDGE"):
        return
    _HUB["started"] = True
    threading.Thread(target=_hub_loop, daemon=True, name="orrery-hub").start()


def _start_bridge(profile: str) -> None:
    if profile in _BRIDGES or os.environ.get("ORRERY_NO_BRIDGE"):
        return
    b = _Bridge(profile)
    _BRIDGES[profile] = b
    b.start()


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

    try:
        _start_bridge(profile)
        _start_hub()
    except Exception:
        pass
