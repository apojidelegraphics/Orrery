"""Phone notifications through ntfy (https://ntfy.sh, free, no account): install the ntfy app,
subscribe to your private topic, and Orrery pushes the same events the desktop app shows.

The topic is a long random name, so only you know it. You can point it at your own ntfy server."""
from __future__ import annotations

import json
import secrets
import urllib.request
from typing import Optional

from .info import config, save_config
from .paths import state_dir
from .util import read_json, write_json

DEFAULT = {"on": False, "server": "https://ntfy.sh", "topic": "", "quiet": True}
PRIO = {"routine_failed": 4, "budget_over": 4, "gateway": 4, "health": 4, "nexus_alert": 3, "budget_warn": 3}


def settings() -> dict:
    s = dict(DEFAULT, **((config().get("notifications") or {}).get("phone") or {}))
    if not s["topic"]:
        s["topic"] = "orrery-" + secrets.token_urlsafe(12).replace("_", "x").replace("-", "y").lower()
        _store(s)
    s["subscribe"] = f'{s["server"].rstrip("/")}/{s["topic"]}'
    return s


def _store(s: dict) -> None:
    c = config()
    n = c.get("notifications") or {}
    n["phone"] = {k: s[k] for k in DEFAULT}
    c["notifications"] = n
    save_config(c)


def save(body: dict) -> dict:
    s = settings()
    if "on" in body: s["on"] = bool(body["on"])
    if "quiet" in body: s["quiet"] = bool(body["quiet"])
    srv = str(body.get("server") or "").strip().rstrip("/")
    if srv.startswith("https://") and len(srv) < 200:
        s["server"] = srv
    if body.get("new_topic"):
        s["topic"] = ""
        _store(s)
        return settings()
    _store(s)
    return settings()


def send(title: str, body: str, kind: str = "", s: Optional[dict] = None) -> bool:
    s = s or settings()
    req = urllib.request.Request(f'{s["server"].rstrip("/")}/', method="POST", data=json.dumps({
        "topic": s["topic"], "title": title[:200], "message": (body or title)[:1000],
        "priority": PRIO.get(kind, 3), "tags": ["ringed_planet"]}).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return 200 <= r.status < 300
    except Exception:  # noqa: BLE001
        return False


def pump() -> int:
    """Push events the phone hasn't had yet. Called from the service loop."""
    s = settings()
    path = state_dir() / "_phone_push.json"
    st = read_json(path, default=None) or {}
    from .events import feed
    if not s["on"]:
        st["cursor"] = None
        write_json(path, st)
        return 0
    if st.get("cursor") is None:                 # first time on: start from now, no flood of old news
        st["cursor"] = feed(None)["cursor"]
        write_json(path, st)
        return 0
    f = feed(int(st["cursor"]), include_quiet=not s["quiet"])
    n = 0
    for e in f["events"][-10:]:
        if send(e.get("title", "Orrery"), e.get("body", ""), e.get("kind", ""), s):
            n += 1
    st["cursor"] = f["cursor"]
    write_json(path, st)
    return n
