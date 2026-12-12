"""Keeps each agent's status showing on its platforms.

Discord  -> the bot's custom status (needs discord.py; `pip install "orrery-agents[discord]"`)
Telegram -> the bot's short description (plain HTTPS, no extra packages)
Only sends an update when the text actually changes. Tokens are read from each
profile's .env and are never printed or written anywhere.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Dict, Optional

from . import store
from .agents import Agent, discover
from .paths import orrery_home
from .util import write_json

log = logging.getLogger("orrery.daemon")
TICK = 20


def _setup_logging() -> list:
    root = logging.getLogger("orrery")
    root.setLevel(logging.INFO)
    fh = logging.FileHandler(orrery_home() / "daemon.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    sh = logging.StreamHandler()
    for h in (fh, sh):
        root.addHandler(h)
    return [fh, sh]


def _teardown_logging(handlers: list) -> None:
    root = logging.getLogger("orrery")
    for h in handlers:
        root.removeHandler(h)
        h.close()


class TelegramSync:
    def __init__(self, agent: Agent, token: str):
        self.agent, self._token, self.last, self.last_at = agent, token, None, 0.0
        self.error: Optional[str] = None
        self.stopped = False

    def _call(self, text: str) -> bool:
        url = f"https://api.telegram.org/bot{self._token}/setMyShortDescription"
        body = urllib.parse.urlencode({"short_description": text[:120]}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=15) as r:
                ok = json.loads(r.read().decode()).get("ok", False)
                self.error = None if ok else "Telegram refused the update"
                return ok
        except Exception as e:  # never include the URL: it contains the token
            self.error = f"update failed ({type(e).__name__})"
            log.warning("%s: telegram update failed (%s)", self.agent.name, type(e).__name__)
            return False

    async def push(self, text: str, presence: str = "online") -> None:
        if text == self.last or time.time() - self.last_at < 60:
            return
        ok = await asyncio.get_running_loop().run_in_executor(None, self._call, text)
        if ok:
            self.last, self.last_at = text, time.time()
            log.info("%s: telegram -> %s", self.agent.name, text)


class DiscordSync:
    """One Discord bot session per agent. Reconnects on its own if the network drops."""

    def __init__(self, agent: Agent, token: str):
        import discord  # optional dependency
        self.discord = discord
        self.agent, self._token, self.last = agent, token, None
        self.last_presence = None
        self.client = None
        self.ready = asyncio.Event()
        self.error: Optional[str] = None
        self.stopped = False

    def _new_client(self):
        c = self.discord.Client(intents=self.discord.Intents.none())

        @c.event
        async def on_ready():
            self.ready.set()
            self.error = None
            self.last = None
            self.last_presence = None
            log.info("%s: discord connected as %s", self.agent.name, c.user)

        return c

    async def start(self) -> None:
        delay = 15
        while not self.stopped:
            self.client = self._new_client()
            try:
                await self.client.start(self._token)
            except self.discord.LoginFailure:
                self.error = "Discord rejected the bot token"
                log.warning("%s: %s; not retrying", self.agent.name, self.error)
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                name = type(e).__name__
                self.error = ("certificate problem (can't verify discord.com)" if "Certificate" in name or "SSL" in name
                              else f"connection failed ({name})")
                log.warning("%s: discord %s; retrying in %ss", self.agent.name, self.error, delay)
            finally:
                self.ready.clear()
                try:
                    await self.client.close()
                except Exception:
                    pass
            await asyncio.sleep(delay)
            delay = min(delay * 2, 300)

    @property
    def connected(self) -> bool:
        return self.ready.is_set()

    async def push(self, text: str, presence: str = "online") -> None:
        if not self.ready.is_set() or (text == self.last and presence == self.last_presence):
            return
        try:
            act = self.discord.CustomActivity(name=text) if text else None
            status = {"online": self.discord.Status.online, "idle": self.discord.Status.idle,
                      "dnd": self.discord.Status.dnd, "invisible": self.discord.Status.invisible}.get(presence, self.discord.Status.online)
            await self.client.change_presence(activity=act, status=status)
            self.last, self.last_presence = text, presence
            log.info("%s: discord -> %s (%s)", self.agent.name, text or "(cleared)", presence)
        except Exception as e:
            log.warning("%s: discord presence failed (%s)", self.agent.name, type(e).__name__)


async def run(only: Optional[list] = None, platforms: Optional[list] = None, once: bool = False) -> None:
    handlers = _setup_logging()
    try:
        await _run(only, platforms, once)
    finally:
        _teardown_logging(handlers)


async def _run(only: Optional[list], platforms: Optional[list], once: bool) -> None:
    from .util import use_bundled_certs
    use_bundled_certs()
    other = heartbeat()
    if other and other.get("alive") and other.get("pid") != os.getpid() and _pid_running(other.get("pid")):
        log.info("another Orrery daemon is already running (pid %s); leaving it in charge", other.get("pid"))
        return
    api_srv = None
    if not once:
        from .api import API_PORT, serve_background
        from .info import config
        port = int(config().get("api_port") or API_PORT)
        api_srv = serve_background(port)
        log.info("phone/web API on 127.0.0.1:%s%s", port, "" if api_srv else " (already in use, skipped)")
    agents = [a for a in discover() if not only or a.name in only]
    syncs: Dict[str, list] = {}
    tasks = []
    problem: Optional[str] = None
    for a in agents:
        env = a.env()
        lst = []
        if "discord" in a.platforms and (not platforms or "discord" in platforms) and env.get("DISCORD_BOT_TOKEN"):
            try:
                d = DiscordSync(a, env["DISCORD_BOT_TOKEN"])
                tasks.append(asyncio.create_task(d.start()))
                lst.append(d)
            except ImportError:
                problem = "discord.py isn't installed for this copy of Orrery, so Discord statuses are off"
                log.warning("discord.py isn't installed; Discord statuses are off (pip install 'orrery-agents[discord]')")
        if "telegram" in a.platforms and (not platforms or "telegram" in platforms) and env.get("TELEGRAM_BOT_TOKEN"):
            lst.append(TelegramSync(a, env["TELEGRAM_BOT_TOKEN"]))
        del env
        if lst:
            syncs[a.name] = lst
    log.info("orrery daemon: %d agents, %d connections", len(syncs), sum(len(v) for v in syncs.values()))
    beat_path = orrery_home() / "daemon.json"
    while True:
        store.prune_expired()
        data = store.load()
        beat = {"pid": os.getpid(), "at": time.time(), "agents": {}, "problem": problem}
        for name, lst in syncs.items():
            st = store.resolve(name, data=data)
            pres = store.presence(name, st, data=data)
            for s in lst:
                await s.push(st.text, pres)
            beat["agents"][name] = {
                "kind": st.kind, "text": st.text, "presence": pres,
                "platforms": [type(s).__name__.replace("Sync", "").lower() for s in lst],
                "connected": all(getattr(s, "connected", True) for s in lst),
                "error": next((s.error for s in lst if getattr(s, "error", None)), None),
            }
        write_json(beat_path, beat)
        if once:
            break
        await asyncio.sleep(TICK)
    for name, lst in syncs.items():
        for s in lst:
            s.stopped = True
    for t in tasks:
        t.cancel()
    if api_srv:
        api_srv.shutdown()


def _pid_running(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except Exception:
        return False


def heartbeat() -> Optional[dict]:
    from .util import read_json
    b = read_json(orrery_home() / "daemon.json", default=None)
    if not b:
        return None
    b["alive"] = time.time() - float(b.get("at", 0)) < TICK * 4
    b["seen"] = datetime.fromtimestamp(float(b.get("at", 0))).strftime("%H:%M:%S")
    return b
