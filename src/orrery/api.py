"""Local JSON API for the desktop app (and the GitHub Pages app over Tailscale).

Binds to 127.0.0.1 by default. Every request needs the token in
~/.hermes/orrery/token (created on first run, readable only by you).
Never returns secrets.
"""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .info import routine_ok, status_words
from . import __version__, store
from .agents import discover, find
from .durations import human_left, parse_until
from .info import config, handoffs, health, routines
from .paths import orrery_home


def _new_key() -> str:
    """Easy to type on a phone: 6 groups of 4 letters/digits, no look-alikes (0/O, 1/l/I). ~120 bits."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(6))


def token() -> str:
    p = orrery_home() / "token"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_new_key(), encoding="utf-8")
        os.chmod(p, 0o600)
    return p.read_text(encoding="utf-8").strip()


def rotate_token() -> str:
    """Make a new key. Every phone that used the old one is signed out."""
    p = orrery_home() / "token"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(_new_key(), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(p)
    return token()


def _agents_payload():
    from .live import shown
    from .usage import summary
    rs = routines()
    cfg = store.load()
    roles = config().get("roles") or {}
    use = summary()["agents"]
    busy = store.presence_settings(cfg)["working"]
    out = []
    for a in discover():
        st = store.resolve(a.name)
        lv = shown(a.name)
        nxt = next((r for r in rs if r.agent == a.name and r.enabled and r.next_run), None)
        out.append({"name": a.name, "title": a.title, "platforms": a.platforms,
                    "status": {"kind": st.kind, "text": st.text, "until": st.until.isoformat() if st.until else None,
                               "left": human_left(st.until) if st.until else None, "next_default": st.next_default,
                               "set_at": ((cfg["agents"].get(a.name) or {}).get("custom") or {}).get("set_at") if st.kind == "custom" else None},
                    "live": lv,
                    "presence": (pres := store.presence(a.name, st, data=cfg)),
                    "working": pres == busy,          # 1.1.2: same rule as the display board, the widget and Discord
                    "last_active": store.last_activity(a.name) or None,
                    "role": roles.get(a.name, ""),
                    "tokens_today": (use.get(a.name) or {}).get("today", 0),
                    "rotate_minutes": st.rotate_minutes,
                    "defaults": store.defaults(a.name),
                    "next_routine": {"name": nxt.name, "at": nxt.next_run.isoformat()} if nxt else None})
    return out


def _orbit_payload() -> dict:
    from .orbit import placement, rings
    c = config()
    return {"orbit": placement(c), "rings": rings(c)}


def _from_phone(headers) -> bool:
    """True when a request came in through Tailscale (the phone app) rather than from this computer.
    Adding agents and saving bot tokens is only allowed from the computer itself."""
    return any(headers.get(h) for h in ("Tailscale-User-Login", "Tailscale-User-Name", "X-Forwarded-For", "X-Forwarded-Host"))


# The phone/web app on GitHub Pages. It still needs your token for every request.
DEFAULT_ORIGINS = ("https://apojidelegraphics.github.io",)
API_PORT = 9230


def _settings() -> dict:
    c = config()
    data = store.load()
    from .orbit import placement, rings
    return {"version": __version__, "orbit": placement(c), "rings": rings(c), "roles": c.get("roles") or {},
            "rotate_minutes": int(data.get("rotate_minutes") or store.DEFAULT_ROTATE),
            "presence": store.presence_settings(data), "handoffs_dir": c.get("handoffs_dir") or "",
            "api_port": int(c.get("api_port") or API_PORT), "allowed_origins": c.get("allowed_origins") or [],
            "agents": [a.name for a in discover()]}


def _save_settings(body: dict) -> dict:
    from .info import save_config
    c = config()
    if "rings" in body or "orbit" in body:
        from .orbit import clean_orbit, clean_rings, placement, rings
        rl = clean_rings(body["rings"]) if "rings" in body else rings(c)
        c["rings"] = rl
        c["orbit"] = clean_orbit(body["orbit"] if "orbit" in body else placement(c), rl)
    if "handoffs_dir" in body:
        v = str(body["handoffs_dir"] or "").strip()
        if v:
            c["handoffs_dir"] = v
        else:
            c.pop("handoffs_dir", None)
    if "allowed_origins" in body:
        c["allowed_origins"] = [str(x).strip().rstrip("/") for x in body["allowed_origins"] if str(x).strip().startswith("https://")]
    save_config(c)
    if "rotate_minutes" in body:
        store.set_rotate(int(body["rotate_minutes"]), None)
    if "presence" in body:
        p = body["presence"] or {}
        store.set_presence_settings(p.get("working"), p.get("idle"),
                                    int(p["idle_after"]) if p.get("idle_after") not in (None, "") else None)
    return _settings()


def _phone_share() -> dict:
    """Share Orrery's phone API on your tailnet only (like `tailscale serve --bg PORT` in Terminal)."""
    from . import tailnet
    port = int(config().get("api_port") or API_PORT)
    r = tailnet.serve(port, True)
    return {**r, **_phone_info()} if r.get("ok") else r


def _phone_stop() -> dict:
    """Stop sharing Orrery on the tailnet (the opposite of Share)."""
    from . import tailnet
    port = int(config().get("api_port") or API_PORT)
    r = tailnet.serve(port, False)
    return {**r, **_phone_info()} if r.get("ok") else r


def _phone_info(force: bool = False) -> dict:
    """How the phone app can reach this computer: the fixed API port and, if Tailscale is set up, its HTTPS address.
    The Tailscale check runs in the background, so this answers at once ("checking": true while it runs)."""
    import socket
    from . import tailnet
    c = config()
    port = int(c.get("api_port") or API_PORT)
    with socket.socket() as s:
        s.settimeout(0.3)
        up = s.connect_ex(("127.0.0.1", port)) == 0
    ts = tailnet.status(port, force=force, wait=3 if force else 1.5)
    manual = (c.get("phone_url") or "").strip().rstrip("/")
    url = manual or (f"https://{ts['dns']}" if ts.get("dns") else None)
    info = {"port": port, "daemon_api": up, "url": url, "manual_url": manual or None,
            "serving": bool(ts.get("serving")) or bool(url and not ts.get("serving") and _answers(url)),
            "token": token(), "checking": bool(ts.get("checking")), "widget": bool(c.get("widget_share")),
            "tailscale": {"installed": ts.get("installed"), "backend": ts.get("backend"), "error": ts.get("error"), "via": ts.get("via")}}
    try:                                   # for troubleshooting only; no keys in here
        from .util import write_json
        write_json(orrery_home() / "state" / "_tailscale.json", {**{k: v for k, v in ts.items()}, "url": url, "serving": info["serving"]})
    except OSError:
        pass
    return info


_PING: dict = {}


def _answers(url: str) -> bool:
    """Does Orrery answer at its tailnet address? (When Tailscale won't say whether it's shared.)"""
    hit = _PING.get(url)
    if hit and __import__("time").time() - hit[0] < 30:
        return hit[1]
    import urllib.request
    from .util import use_bundled_certs
    use_bundled_certs()
    try:
        with urllib.request.urlopen(url + "/api/ping", timeout=2.5) as r:  # noqa: S310 (your own tailnet address)
            ok = b'"orrery"' in r.read(200)
    except Exception:  # noqa: BLE001
        ok = False
    _PING[url] = (__import__("time").time(), ok)
    return ok


def _set_phone_url(url: str) -> dict:
    """Type the address yourself when Tailscale won't tell Orrery (Phone page)."""
    from urllib.parse import urlparse as _u
    from .info import save_config
    url = (url or "").strip().rstrip("/")
    if url and not url.startswith("https://"):
        url = "https://" + url
    if url and not (_u(url).hostname or "").count("."):
        raise ValueError("That doesn't look like an address. It ends in .ts.net, like https://my-mac.tail1234.ts.net")
    c = config()
    if url:
        c["phone_url"] = url
    else:
        c.pop("phone_url", None)
    save_config(c)
    return _phone_info()


class Handler(BaseHTTPRequestHandler):
    server_version = f"orrery/{__version__}"

    def log_message(self, *a):  # quiet
        pass

    def _origin_ok(self) -> str:
        allowed = set(config().get("allowed_origins", [])) | set(DEFAULT_ORIGINS)
        o = self.headers.get("Origin", "")
        return o if o in allowed else ""

    def _send(self, code: int, body) -> None:
        data = json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        o = self._origin_ok()
        if o:
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        o = self._origin_ok()
        if o:
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Orrery-Key")
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            if self.headers.get("Access-Control-Request-Private-Network"):
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def _authed(self) -> bool:
        auth = self.headers.get("Authorization", "")
        got = auth[7:].strip() if auth.startswith("Bearer ") else auth.strip()
        alt = self.headers.get("X-Orrery-Key", "").strip()
        tok = token()
        if (got and secrets.compare_digest(got, tok)) or (alt and secrets.compare_digest(alt, tok)):
            return True
        why = "no key was sent" if not (got or alt) else f"the key ending …{(alt or got)[-4:]} isn't this computer's key"
        import logging
        logging.getLogger("orrery.api").warning("refused a request from %s: %s (this computer's key ends …%s)",
                                                self.headers.get("Origin") or "this computer", why, tok[-4:])
        self._send(401, {"error": "bad or missing key", "why": why})
        return False

    def do_GET(self):                       # 1.1.1: one bad request never takes the API down
        self._safe(self._do_GET)

    def do_POST(self):
        self._safe(self._do_POST)

    def _safe(self, fn):
        try:
            fn()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger("orrery.api").exception("request %s failed", urlparse(self.path).path)
            try:
                self._send(500, {"error": f"Orrery hit a problem ({type(e).__name__}). It's in the log; try again."})
            except Exception:  # noqa: BLE001
                pass

    def _do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/ping":                   # no key needed: lets the phone app tell "can't reach" from "wrong key"
            return self._send(200, {"orrery": True, "version": __version__})
        if path == "/api/widget":                 # no key: a small read-only summary for the iPhone widget, only when you turn it on
            if not config().get("widget_share"):
                return self._send(200, {"off": True, "version": __version__})
            from .widget import summary as _wsum
            return self._send(200, _wsum())
        if path == "/api/display" and "dk=" in (urlparse(self.path).query or ""):   # the read-only display link
            from .display import key_ok, summary as dsum
            dk = parse_qs(urlparse(self.path).query).get("dk", [""])[0]
            return self._send(200, dsum()) if key_ok(dk) else self._send(401, {"error": "This display link was turned off or replaced"})
        if not self._authed():
            return
        if path == "/api/agents":
            return self._send(200, _agents_payload())
        if path == "/api/routines":
            from .info import deliver_label
            return self._send(200, [{**asdict(r), "deliver_label": deliver_label(r.deliver), "ok": routine_ok(r.last_status), "status_label": status_words(r.last_status, r.last_run)} for r in routines()])
        if path == "/api/handoffs":
            return self._send(200, [{**asdict(h), "path": str(h.path)} for h in handoffs()])
        if path == "/api/health":
            return self._send(200, [asdict(c) for c in health()])
        if path == "/api/version":
            return self._send(200, {"version": __version__})
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        if path == "/api/activity":
            from .activity import recent
            return self._send(200, recent(int(q.get("limit") or 60), int(q.get("days") or 3)))
        if path == "/api/usage":
            from .usage import summary
            return self._send(200, summary())
        if path == "/api/personas":
            from .personas import personas
            return self._send(200, personas())
        if path == "/api/logs":
            from .logs import read
            return self._send(200, read(q.get("source", "gateway"), q.get("agent") or None, q.get("level") or None,
                                        q.get("q") or None, int(q.get("lines") or 300)))
        if path == "/api/settings":
            return self._send(200, _settings())
        if path == "/api/limits":
            from .limits import plan_limits
            return self._send(200, plan_limits(refresh=q.get("refresh") == "1"))
        if path == "/api/phone":
            return self._send(200, _phone_info(force=q.get("refresh") == "1"))
        if path == "/api/nexus-usage":
            from .account import AccountError, nexus_usage
            try:
                return self._send(200, nexus_usage(refresh=q.get("refresh") == "1"))
            except AccountError as e:
                return self._send(200, {"signed_in": False, "error": str(e)})
        if path == "/api/account":
            from .account import status
            return self._send(200, status())
        if path == "/api/templates":
            from .templates import all_templates
            return self._send(200, all_templates())
        if path == "/api/routine/get":
            from .routine_edit import PRESETS, get
            try:
                return self._send(200, {**get(q.get("agent", ""), q.get("id", "")), "presets": PRESETS})
            except ValueError as e:
                return self._send(404, {"error": str(e)})
        if path == "/api/chat":
            from .chat import history
            try:
                return self._send(200, history(q.get("agent", "")))
            except ValueError as e:
                return self._send(404, {"error": str(e)})
        if path == "/api/costs":
            from .usage import costs
            return self._send(200, costs(int(q.get("days") or 7)))
        if path == "/api/checkups":
            from .checkups import run
            return self._send(200, run(force=q.get("force") == "1"))
        if path == "/api/events":
            from .events import collect, feed
            try:
                from .guard import tick
                tick()
            except Exception:  # noqa: BLE001
                pass
            evs = collect()
            if "since" in q:                       # cursor mode (0.10+): {events, cursor}
                return self._send(200, feed(int(q["since"]) if q["since"].lstrip("-").isdigit() and int(q["since"]) >= 0 else None))
            return self._send(200, evs)
        if path == "/api/notifications":
            from .events import prefs
            return self._send(200, prefs())
        if path == "/api/platforms":
            from .platforms import catalog
            return self._send(200, catalog())
        if path == "/api/setup/agents":
            from .agent_setup import found
            from .orbit import rings
            return self._send(200, {"agents": found(), "rings": rings(), "local": not _from_phone(self.headers)})
        if path == "/api/overview":
            from .daemon import heartbeat
            from .info import gateway
            from .live import daemon_problem, legacy_active
            from .usage import summary
            b = heartbeat()
            plats = sorted({p for a in discover() for p in a.platforms})
            use = summary()
            hs = handoffs()
            rs = routines()
            alerts = []
            if legacy_active():
                alerts.append("The older live-status plugin is still setting your statuses")
            if daemon_problem():
                alerts.append(daemon_problem())
            from .info import discord_reconnects_today
            for n, c in sorted(discord_reconnects_today().items(), key=lambda kv: -kv[1])[:2]:
                if c >= 5:
                    alerts.append(f"{n}: Hermes restarted its Discord connection {c} times today")
            for r in rs:
                if r.enabled and not routine_ok(r.last_status):
                    alerts.append(f"{r.agent}: routine \u201c{r.name}\u201d last run {status_words(r.last_status)}")
            return self._send(200, {"version": __version__, "platforms": plats,
                                    "daemon": bool(b and b.get("alive")), "daemon_problem": daemon_problem(),
                                    "legacy_live_status": legacy_active(),
                                    "routines": len(rs), "handoffs_open": sum(1 for h in hs if h.status == "open"),
                                    "handoffs": [{"title": h.title, "sender": h.sender, "receiver": h.receiver, "status": h.status}
                                                 for h in hs[:4]],
                                    "gateway": gateway(), "tokens_today": use["today"], "hourly": use["hourly"],
                                    "alerts": alerts[:4], **_orbit_payload()})
        got = _v010_get(path, q)
        if got is not None:
            return self._send(*got)
        self._send(404, {"error": "not found"})

    def _do_POST(self):
        if not self._authed():
            return
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(min(n, 262144)) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "bad json"})
        path = urlparse(self.path).path
        got = _v010_post(path, body, _from_phone(self.headers))
        if got is not None:
            return self._send(*got)
        if path == "/api/setup":
            from . import setup as _setup
            lines: list = []
            try:
                _setup.run(replace_live_status=bool(body.get("replace_live_status", True)), service=True,
                           restart=bool(body.get("restart", True)), say=lines.append)
            except Exception as e:  # report, never crash the API
                lines.append(f"Setup stopped: {type(e).__name__}")
                return self._send(500, {"error": "setup failed", "lines": lines})
            return self._send(200, {"ok": True, "lines": lines})
        if path.startswith("/api/setup/"):
            return self._setup_post(path, body)
        if path.startswith(("/api/account/", "/api/templates/", "/api/routine/", "/api/chat/", "/api/checkups/")) or path == "/api/notifications":
            return self._more_post(path, body)
        if path == "/api/routine":
            from .info import routine_action
            a = find(str(body.get("agent", "")))
            if not a:
                return self._send(404, {"error": "no such agent"})
            try:
                ok, msg = routine_action(a, str(body.get("id", "")), str(body.get("action", "")))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            return self._send(200 if ok else 500, {"ok": ok, "message": msg, **({} if ok else {"error": msg})})
        if path == "/api/gateway/restart":
            from .info import restart_gateway
            ok, msg = restart_gateway()
            return self._send(200 if ok else 500, {"ok": ok, "message": msg, **({} if ok else {"error": msg})})
        if path == "/api/phone/stop":
            return self._send(200, _phone_stop())
        if path == "/api/phone/new-key":
            rotate_token()
            return self._send(200, {"ok": True, **_phone_info()})
        if path == "/api/phone/address":
            if _from_phone(self.headers):
                return self._send(403, {"error": "Change this on your computer"})
            try:
                return self._send(200, _set_phone_url(str(body.get("url") or "")))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
        if path == "/api/phone/widget":
            if _from_phone(self.headers):
                return self._send(403, {"error": "Change this on your computer"})
            from .info import save_config
            c = config()
            c["widget_share"] = bool(body.get("on"))
            save_config(c)
            return self._send(200, _phone_info())
        if path == "/api/phone/share":
            return self._send(200, _phone_share())
        if path == "/api/settings":
            try:
                return self._send(200, _save_settings(body))
            except (TypeError, ValueError) as e:
                return self._send(400, {"error": str(e)})
        if path == "/api/persona":
            from .personas import set_role, set_soul
            a = find(str(body.get("agent", "")))
            if not a:
                return self._send(404, {"error": "no such agent"})
            try:
                if "role" in body:
                    set_role(a.name, str(body["role"]))
                if "soul" in body:
                    set_soul(a.name, str(body["soul"]))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, {"ok": True})
        if path == "/api/rotate":
            try:
                store.set_rotate(int(body.get("minutes", 0)), body.get("agent") or None)
            except (TypeError, ValueError) as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, {"ok": True})
        a = find(str(body.get("agent", "")))
        if not a:
            return self._send(404, {"error": "no such agent"})
        try:
            if path == "/api/status":
                c = store.set_custom(a.name, body.get("text", ""), parse_until(body.get("for")))
                return self._send(200, c)
            if path == "/api/clear":
                store.clear_custom(a.name)
                return self._send(200, {"ok": True})
            if path == "/api/defaults":
                data = store.load()
                lines = [str(x) for x in body.get("defaults", []) if str(x).strip()]
                data["agents"].setdefault(a.name, {})["defaults"] = [" ".join(l.split())[:128] for l in lines]
                store.save(data)
                return self._send(200, {"defaults": store.defaults(a.name)})
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        self._send(404, {"error": "not found"})


def _setup_post(self, path: str, body: dict):
    from . import agent_setup, platforms
    if _from_phone(self.headers):
        return self._send(403, {"error": "Set agents up on your computer. The phone app can't save bot tokens."})
    lines: list = []
    try:
        if path == "/api/setup/verify":
            return self._send(200, platforms.verify(str(body.get("platform", "")), body.get("values") or {}))
        if path == "/api/setup/check-name":
            agent_setup.check_name(body.get("name"))
            return self._send(200, {"ok": True})
        if path == "/api/setup/save":
            agent_setup.apply(str(body.get("agent", "")), body, lines.append)
        elif path == "/api/setup/create":
            name = agent_setup.create(body, lines.append)
            body = dict(body, agent=name)
        else:
            return self._send(404, {"error": "not found"})
        if body.get("restart"):
            from .info import restart_gateway
            ok, msg = restart_gateway()
            lines.append("Restarted your agents" if ok else f"Restart didn't finish: {msg}")
        return self._send(200, {"ok": True, "agent": body.get("agent"), "lines": lines})
    except (ValueError, RuntimeError, OSError) as e:
        return self._send(400, {"error": str(e), "lines": lines})


Handler._setup_post = _setup_post


def _more_post(self, path: str, body: dict):
    """Account, templates, routine editor, chat, check-up fixes and notification settings."""
    from . import account
    phone = _from_phone(self.headers)
    try:
        if path.startswith("/api/account/"):
            if phone:
                return self._send(403, {"error": "Sign in on your computer"})
            if path == "/api/account/signin":
                return self._send(200, account.sign_in(body.get("email", ""), body.get("password", "")))
            if path == "/api/account/signout":
                account.sign_out()
                return self._send(200, account.status())
            if path == "/api/account/push":
                return self._send(200, account.push())
            if path == "/api/account/pull":
                return self._send(200, account.pull())
            if path == "/api/account/phone":
                info = _phone_info() if body.get("on") else {}
                return self._send(200, account.set_phone_signin(bool(body.get("on")), info.get("url"), info.get("token")))
        if path == "/api/templates/save":
            from .templates import from_agent, save_template
            t = from_agent(str(body["agent"]), str(body.get("name") or "")) if body.get("agent") else save_template(body)
            return self._send(200, t)
        if path == "/api/templates/delete":
            from .templates import delete_template
            delete_template(str(body.get("id", "")))
            return self._send(200, {"ok": True})
        if path.startswith("/api/routine/"):
            from . import routine_edit as re_
            a, jid = str(body.get("agent", "")), str(body.get("id", ""))
            if path == "/api/routine/create":
                ok, msg = re_.create(a, str(body.get("schedule", "")), str(body.get("prompt", "")), str(body.get("name", "")), str(body.get("deliver", "")))
            elif path == "/api/routine/edit":
                ok, msg = re_.edit(a, jid, *(body.get(k) for k in ("schedule", "prompt", "name", "deliver")))
            elif path == "/api/routine/remove":
                ok, msg = re_.remove(a, jid)
            else:
                return self._send(404, {"error": "not found"})
            return self._send(200 if ok else 500, {"ok": ok, "message": msg, **({} if ok else {"error": msg})})
        if path == "/api/chat/send":
            from .chat import send
            return self._send(200, send(str(body.get("agent", "")), str(body.get("text", ""))))
        if path == "/api/chat/clear":
            from .chat import clear, history
            clear(str(body.get("agent", "")))
            return self._send(200, history(str(body.get("agent", ""))))
        if path == "/api/checkups/fix":
            from .checkups import apply_fix
            if phone and body.get("action") in ("repoint_path", "download_icloud", "open_fda"):
                return self._send(403, {"error": "Do this one on your computer"})
            return self._send(200, apply_fix(str(body.get("action", "")), body.get("args") or {}))
        if path == "/api/notifications":
            from .events import save_prefs
            return self._send(200, save_prefs(body))
    except account.AccountError as e:
        return self._send(400, {"error": str(e)})
    except (ValueError, KeyError, RuntimeError, OSError) as e:
        return self._send(400, {"error": str(e)})
    return self._send(404, {"error": "not found"})


Handler._more_post = _more_post


def serve_background(port: int = API_PORT):
    """Start the API in a thread (the status daemon does this so the phone app has a fixed address).
    Returns the server, or None if the port is taken (another Orrery already serves it)."""
    import threading
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        return None
    token()
    threading.Thread(target=srv.serve_forever, name="orrery-api", daemon=True).start()
    return srv


def serve(host: str = "127.0.0.1", port: int = 9230) -> None:
    tok = token()
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"Orrery API on http://{host}:{srv.server_address[1]}  (token in {orrery_home() / 'token'})", flush=True)
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("Warning: listening beyond this computer. Prefer `tailscale serve` in front of 127.0.0.1.")
    del tok
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


# ---------- 0.10: budget, away, history, memory, models, handoff board, ring presets, alerts ----------
def _v010_get(path: str, q: dict):
    try:
        if path == "/api/budget":
            from .guard import budget
            return 200, budget()
        if path == "/api/away":
            from .guard import away
            return 200, away()
        if path == "/api/nexus-alerts":
            from .guard import nexus_settings
            return 200, nexus_settings()
        if path == "/api/routine/history":
            from .history import runs
            return 200, runs(q.get("agent", ""), q.get("id", ""), int(q.get("limit") or 20))
        if path == "/api/routine/output":
            from .history import output
            return 200, output(q.get("agent", ""), q.get("id", ""), q.get("run", ""))
        if path == "/api/memory":
            from .memory_view import agent_memory, agents
            return 200, (agent_memory(q["agent"]) if q.get("agent") else {"agents": agents()})
        if path == "/api/memory/facts":
            from .memory_view import facts
            return 200, facts(q.get("q", ""), q.get("category", ""), q.get("agent", ""), int(q.get("limit") or 200))
        if path == "/api/models":
            from .models import catalog
            return 200, catalog(q.get("agent") or None)
        if path == "/api/ring-presets":
            from .orbit import placement, rings
            from .presets import presets
            return 200, {"presets": presets(), "rings": rings(), "orbit": placement()}
        if path == "/api/phone-push":
            from .phone_push import settings
            return 200, settings()
        if path == "/api/health-scores":
            from .healthscore import scores
            return 200, scores(force=q.get("force") == "1")
        if path == "/api/ask":
            from .ask import history
            return 200, history()
        if path == "/api/chains":
            from .chains import chains, log_items
            return 200, {"chains": chains(), "log": log_items()[-30:]}
        if path == "/api/memory/conflicts":
            from .memory_view import conflicts
            return 200, conflicts()
        if path == "/api/memory/flags":
            from .memory_view import flags
            return 200, flags()
        if path == "/api/inbox":
            from .inbox import conversations
            return 200, conversations(int(q.get("hours") or 72))
        if path == "/api/snapshots":
            from .snapshots import list_all
            return 200, list_all()
        if path == "/api/snapshots/changes":
            from .snapshots import changes
            return 200, changes(q.get("name", ""))
        if path == "/api/display":
            from .display import summary as dsum
            return 200, dsum()
        if path == "/api/display/settings":
            from .display import settings as dset
            return 200, dset()
        if path == "/api/whatsnew":                     # 1.1.0: the What's new popup
            from .whatsnew import as_dict
            return 200, as_dict(q.get("surface") or None)
        if path == "/api/events/recent":
            from .events import recent
            return 200, recent(int(q.get("n") or 30))
    except ValueError as e:
        return 400, {"error": str(e)}
    return None


def _v010_post(path: str, body: dict, phone: bool):
    try:
        if path == "/api/budget":
            from .guard import save_budget
            return 200, save_budget(body)
        if path == "/api/budget/resume":
            from .guard import budget, budget_resume
            return 200, {"resumed": budget_resume(), **budget()}
        if path == "/api/away":
            from .guard import save_away
            return 200, save_away(body)
        if path == "/api/nexus-alerts":
            from .guard import save_nexus
            return 200, save_nexus(body)
        if path == "/api/models":
            if phone:
                return 403, {"error": "Change models on your computer"}
            from .models import set_model
            return 200, set_model(str(body.get("agent", "")), str(body.get("model", "")), body.get("provider"))
        if path == "/api/handoffs/move":
            from .info import move_handoff
            h = move_handoff(str(body.get("id", "")), str(body.get("status", "")))
            return 200, {"id": h.id, "status": h.status}
        if path == "/api/ring-presets":
            from .presets import save_presets
            return 200, {"presets": save_presets(body.get("presets") or [])}
        if path == "/api/status/ring":
            from .presets import set_ring
            return 200, set_ring(str(body.get("ring", "")), (body.get("text") or "").strip() or None, int(body.get("minutes") or 0))
        if path == "/api/phone-push":
            from .phone_push import save, send, settings, unsubscribe
            if body.get("test"):
                n = send("Orrery", "Notifications on this phone are working.", "test")
                return (200 if n else 502), {"sent": n, **settings(), **({} if n else {"error": "No phone got it. Turn notifications on in the Orrery app on your phone first."})}
            if "remove" in body:
                return 200, unsubscribe(device_index=int(body["remove"]))
            return 200, save(body)
        if path == "/api/ask":
            from .ask import ask, set_agent
            if body.get("agent"):
                set_agent(str(body["agent"]))
            if body.get("q"):
                return 200, ask(str(body["q"]))
            from .ask import history
            return 200, history()
        if path == "/api/ask/clear":
            from .ask import clear, history
            clear()
            return 200, history()
        if path == "/api/chains":
            from .chains import add, chains
            add(str(body.get("after_agent", "")), str(body.get("after_job", "")), str(body.get("then_agent", "")),
                str(body.get("then_job", "")), str(body.get("when", "ok")))
            return 200, {"chains": chains()}
        if path == "/api/whatsnew/seen":
            from .whatsnew import as_dict, mark_seen
            mark_seen(str(body.get("surface") or "app")[:20])
            return 200, as_dict()
        if path == "/api/chains/remove":
            from .chains import chains, remove
            remove(str(body.get("id", "")))
            return 200, {"chains": chains()}
        if path == "/api/memory/flag":
            from .memory_view import flag_fact
            return 200, flag_fact(int(body.get("id") or 0), str(body.get("kind", "")), str(body.get("note") or ""), str(body.get("to") or "plutarch"))
        if path == "/api/inbox/reply":
            from .inbox import reply
            return 200, {"ok": reply(str(body.get("agent", "")), str(body.get("platform", "")), str(body.get("chat_id", "")),
                                     str(body.get("thread_id") or ""), str(body.get("text") or ""))}
        if path == "/api/inbox/handoff":
            from .inbox import hand_off
            return 200, {"id": hand_off(str(body.get("agent", "")), str(body.get("to", "")), str(body.get("message") or ""),
                                        str(body.get("where") or ""), str(body.get("note") or ""))}
        if path == "/api/snapshots":
            from .snapshots import take
            return 200, take(str(body.get("note") or ""))
        if path in ("/api/snapshots/restore", "/api/snapshots/delete", "/api/display/settings") and phone:
            return 403, {"error": "Do this on your computer"}
        if path == "/api/snapshots/restore":
            from .snapshots import restore
            return 200, restore(str(body.get("name", "")), body.get("only") or None)
        if path == "/api/snapshots/delete":
            from .snapshots import delete, list_all
            delete(str(body.get("name", "")))
            return 200, list_all()
        if path == "/api/display/settings":
            from .display import save as dsave
            return 200, dsave(body)
        if path == "/api/push/subscribe":
            from .phone_push import subscribe
            return 200, subscribe(body.get("subscription") or {}, str(body.get("device") or ""))
        if path == "/api/push/unsubscribe":
            from .phone_push import unsubscribe
            return 200, unsubscribe(str(body.get("endpoint") or ""))
    except ValueError as e:
        return 400, {"error": str(e)}
    return None
