"""1.1.2: one 'working' rule, Nexus sign-in shared safely, phone sign-out, chat lock, phone timeouts."""
import json
import time
from pathlib import Path

import pytest

from orrery import __version__, account, store

ROOT = Path(__file__).resolve().parents[1]


def test_version():
    assert __version__ == "1.1.2"


def test_working_matches_board(hermes):
    from orrery.api import _agents_payload
    from orrery import widget
    from orrery.widget import summary
    widget._CACHE.update(at=0, value=None)
    store.write_json(store.task_path("atlas"), {"task": None, "at": time.time() - 60})   # active a minute ago, no task now
    A = {a["name"]: a for a in _agents_payload()}
    assert A["atlas"]["working"] is True and A["atlas"]["status"]["kind"] != "task"
    assert A["juniper"]["working"] is False
    W = {a["name"]: a["working"] for a in summary()["agents"]}
    assert all(W[n] == A[n]["working"] for n in A)


def test_nexus_usage_says_why(hermes, monkeypatch):
    from orrery.util import write_json
    from orrery.paths import orrery_home
    write_json(account._path(), {"access_token": "a", "refresh_token": "r", "expires_at": 0, "user_id": "u", "email": "x@y.z"})

    def boom(*a, **k):
        raise account.AccountError("Couldn't reach Nexus. Check your internet connection.")
    monkeypatch.setattr(account, "_http", boom)
    account._USE.update(at=0, value=None)
    out = account.nexus_usage(refresh=True)
    assert out["signed_in"] is False and "reach" in out["error"]
    write_json(orrery_home() / "state" / "nexus-usage.json", {"signed_in": True, "today": {}, "at": 1})
    out = account.nexus_usage(refresh=True)
    assert out["signed_in"] and out["stale"] and out["note"]


def test_refresh_is_locked(hermes, monkeypatch):
    from orrery.util import write_json
    write_json(account._path(), {"access_token": "old", "refresh_token": "r1", "expires_at": 0, "user_id": "u", "email": "x@y.z"})
    calls = []

    def fake(method, path, body=None, token=None, **k):
        calls.append(body)
        return {"access_token": "new", "refresh_token": "r2", "expires_in": 3600}
    monkeypatch.setattr(account, "_http", fake)
    assert account._token() == "new"
    assert account._token() == "new" and len(calls) == 1          # the second call reads the renewed sign-in


def test_chat_one_at_a_time(hermes):
    from orrery import chat
    lk = chat._busy("atlas")
    try:
        with pytest.raises(ValueError):
            chat._busy("atlas")
    finally:
        chat._free(lk)
    chat._free(chat._busy("atlas"))


def test_phone_bits():
    wb = (ROOT / "renderer" / "web-bridge.js").read_text()
    assert "AbortController" in wb and "connection: () =>" in wb
    v = (ROOT / "renderer" / "v112.js").read_text()
    assert "ph-signout" in v and "window.orrery.forget()" in v
    assert "v112.js" in (ROOT / "renderer" / "index.html").read_text()
    app = (ROOT / "renderer" / "app.js").read_text()
    assert "function isWorking" in app and "state.refreshing" in app
    site = (ROOT / "docs" / "index.html").read_text()
    assert "assets/tui-chat.png" in site and (ROOT / "docs" / "assets" / "app-chat.png").exists()
