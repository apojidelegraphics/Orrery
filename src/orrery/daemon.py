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
GRACE = 45          # seconds to wait for the in-Hermes bridge before opening our own Discord session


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
    tg: Dict[str, TelegramSync] = {}
    dc_ok: Dict[str, bool] = {}          # agent -> has a Discord bot
    dc: Dict[str, tuple] = {}            # agent -> (DiscordSync, task) while Orrery runs its own connection
    problem: Optional[str] = None
    for a in agents:
        env = a.env()
        if "discord" in a.platforms and (not platforms or "discord" in platforms) and env.get("DISCORD_BOT_TOKEN"):
            dc_ok[a.name] = True
        if "telegram" in a.platforms and (not platforms or "telegram" in platforms) and env.get("TELEGRAM_BOT_TOKEN"):
            tg[a.name] = TelegramSync(a, env["TELEGRAM_BOT_TOKEN"])
        del env
    by_name = {a.name: a for a in agents}
    names = sorted(set(dc_ok) | set(tg))
    log.info("orrery daemon: %d agents (%d on Discord, %d on Telegram)", len(names), len(dc_ok), len(tg))
    beat_path = orrery_home() / "daemon.json"
    started = time.time()
    diag_at = 0.0
    while True:
        if not once and time.time() - diag_at > 300:
            diag_at = time.time()
            await asyncio.get_running_loop().run_in_executor(None, write_diagnostics)
        if not once:
            await asyncio.get_running_loop().run_in_executor(None, _guards)
        try:                                    # 1.1.1: a bad tick (a broken file, a dropped connection) never stops the loop
            store.prune_expired()
            data = store.load()
            beat = {"pid": os.getpid(), "at": time.time(), "agents": {}, "problem": problem}
            for name in names:
                st = store.resolve(name, data=data)
                pres = store.presence(name, st, data=data)
                entry = {"kind": st.kind, "text": st.text, "presence": pres, "platforms": [], "connected": True, "error": None}
                if name in dc_ok:
                    entry["platforms"].append("discord")
                    br = bridge_state(name)
                    if br and br.get("ready"):
                        # Hermes' own connection shows it (one session, so idle works). Close ours if open.
                        if name in dc:
                            sync, task = dc.pop(name)
                            sync.stopped = True
                            task.cancel()
                            log.info("%s: Discord handled inside Hermes now; closed Orrery's own connection", name)
                        entry["via"] = "hermes"
                        entry["connected"] = True
                        entry["error"] = br.get("error")
                    elif once or time.time() - started > GRACE:
                        # No bridge (older Hermes, or the plugin isn't loaded): use Orrery's own connection.
                        if name not in dc:
                            try:
                                tok = by_name[name].env().get("DISCORD_BOT_TOKEN", "")
                                sync = DiscordSync(by_name[name], tok)
                                del tok
                                dc[name] = (sync, asyncio.create_task(sync.start()))
                            except ImportError:
                                problem = "discord.py isn't installed for this copy of Orrery, so Discord statuses are off"
                                dc_ok.pop(name, None)
                        if name in dc:
                            sync = dc[name][0]
                            await sync.push(st.text, pres)
                            entry["via"] = "orrery"
                            entry["connected"] = sync.connected
                            entry["error"] = sync.error
                    else:
                        entry["connected"], entry["error"] = False, "waiting for Hermes to connect"
                if name in tg:
                    entry["platforms"].append("telegram")
                    await tg[name].push(st.text, pres)
                    entry["error"] = entry["error"] or tg[name].error
                beat["agents"][name] = entry
            beat["problem"] = problem
            write_json(beat_path, beat)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            log.exception("orrery daemon: this round failed (%s); trying again in %ss", type(e).__name__, TICK)
            if once:
                raise
        if once:
            break
        await asyncio.sleep(TICK)
    for sync, task in dc.values():
        sync.stopped = True
        task.cancel()
    if api_srv:
        api_srv.shutdown()


def _guards() -> None:
    """Budget, Away schedule, Nexus alerts, then phone pushes. Never lets a problem stop the status loop."""
    try:
        from .guard import tick
        tick()
    except Exception:  # noqa: BLE001
        log.exception("guard tick failed")
    try:
        from .events import collect
        from .phone_push import pump, settings
        if settings().get("on"):
            collect()       # so routine and gateway news reaches the phone even with the desktop app closed
            pump()
    except Exception:  # noqa: BLE001
        log.exception("phone push failed")


def write_diagnostics() -> None:
    """A snapshot of Orrery's own view (no secrets), for troubleshooting: ~/.hermes/orrery/diagnostics.json."""
    from dataclasses import asdict
    from . import __version__
    out = {"at": time.time(), "version": __version__}
    try:
        from .info import gateway, health
        out["gateway"] = gateway()
        out["health"] = [asdict(c) for c in health()]
    except Exception as e:
        out["health_error"] = type(e).__name__
    try:
        from .limits import plan_limits
        lim = plan_limits()
        out["plan_limits"] = {k: lim.get(k) for k in ("ok", "error", "plan", "provider")} | {"windows": len(lim.get("windows") or [])}
    except Exception as e:
        out["plan_limits_error"] = type(e).__name__
    try:
        from .api import _phone_info
        ph = _phone_info()
        out["phone"] = {k: ph.get(k) for k in ("port", "daemon_api", "url", "serving")}
    except Exception as e:
        out["phone_error"] = type(e).__name__
    try:
        write_json(orrery_home() / "diagnostics.json", out)
    except OSError:
        pass


def bridge_state(name: str) -> Optional[dict]:
    """What the orrery-agent plugin inside Hermes reports about this agent's Discord connection (fresh only)."""
    from .util import read_json
    b = read_json(orrery_home() / "state" / f"{name.lower()}.bridge.json", default=None)
    if isinstance(b, dict) and time.time() - float(b.get("at", 0) or 0) < 60:
        return b
    return None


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
