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
from urllib.parse import urlparse

from . import __version__, store
from .agents import discover, find
from .durations import human_left, parse_until
from .info import config, handoffs, health, routines
from .paths import orrery_home


def token() -> str:
    p = orrery_home() / "token"
    if not p.exists():
        p.write_text(secrets.token_urlsafe(32), encoding="utf-8")
        os.chmod(p, 0o600)
    return p.read_text(encoding="utf-8").strip()


def _agents_payload():
    rs = routines()
    out = []
    for a in discover():
        st = store.resolve(a.name)
        nxt = next((r for r in rs if r.agent == a.name and r.enabled and r.next_run), None)
        out.append({"name": a.name, "title": a.title, "platforms": a.platforms,
                    "status": {"kind": st.kind, "text": st.text, "until": st.until.isoformat() if st.until else None,
                               "left": human_left(st.until) if st.until else None, "next_default": st.next_default},
                    "defaults": store.defaults(a.name),
                    "next_routine": {"name": nxt.name, "at": nxt.next_run.isoformat()} if nxt else None})
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = f"orrery/{__version__}"

    def log_message(self, *a):  # quiet
        pass

    def _origin_ok(self) -> str:
        allowed = set(config().get("allowed_origins", []))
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
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
        self.end_headers()

    def _authed(self) -> bool:
        got = self.headers.get("Authorization", "").removeprefix("Bearer ").strip() if hasattr(str, "removeprefix") \
            else self.headers.get("Authorization", "").replace("Bearer ", "", 1).strip()
        if not secrets.compare_digest(got, token()):
            self._send(401, {"error": "bad or missing token"})
            return False
        return True

    def do_GET(self):
        if not self._authed():
            return
        path = urlparse(self.path).path
        if path == "/api/agents":
            return self._send(200, _agents_payload())
        if path == "/api/routines":
            return self._send(200, [asdict(r) for r in routines()])
        if path == "/api/handoffs":
            return self._send(200, [{**asdict(h), "path": str(h.path)} for h in handoffs()])
        if path == "/api/health":
            return self._send(200, [asdict(c) for c in health()])
        if path == "/api/version":
            return self._send(200, {"version": __version__})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._authed():
            return
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(min(n, 65536)) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "bad json"})
        a = find(str(body.get("agent", "")))
        if not a:
            return self._send(404, {"error": "no such agent"})
        path = urlparse(self.path).path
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


def serve(host: str = "127.0.0.1", port: int = 9230) -> None:
    tok = token()
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"Orrery API on http://{host}:{port}  (token in {orrery_home() / 'token'})")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("Warning: listening beyond this computer. Prefer `tailscale serve` in front of 127.0.0.1.")
    del tok
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
