"""0.9.0: Tailscale check never blocks, manual phone address, widget summary, Nexus usage."""
import json
import os
import time

import pytest


@pytest.fixture()
def home(tmp_path, monkeypatch):
    h = tmp_path / ".hermes"
    (h / "profiles" / "atlas").mkdir(parents=True)
    (h / "profiles" / "atlas" / "config.yaml").write_text("model: demo\n")
    monkeypatch.setenv("HERMES_HOME", str(h))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    return h


def test_clean_env_drops_bundle_paths(monkeypatch):
    from orrery import tailnet
    monkeypatch.setenv("DYLD_LIBRARY_PATH", "/x")
    monkeypatch.setenv("_MEIPASS2", "/y")
    monkeypatch.setenv("PYTHONHOME", "/z")
    e = tailnet.clean_env()
    assert "DYLD_LIBRARY_PATH" not in e and "_MEIPASS2" not in e and "PYTHONHOME" not in e
    assert "/opt/homebrew/bin" in e["PATH"]


def test_status_answers_at_once_and_caches(monkeypatch):
    from orrery import tailnet
    tailnet._CACHE.update(at=0.0, value=None, running=False)
    def slow(port):
        time.sleep(0.6)
        return {"installed": True, "dns": "mac.tail1.ts.net", "backend": "Running", "serving": True}
    monkeypatch.setattr(tailnet, "_probe", slow)
    t = time.time()
    first = tailnet.status(9230)
    assert time.time() - t < 0.3 and first["checking"] is True
    done = tailnet.status(9230, wait=3)
    assert done["dns"] == "mac.tail1.ts.net" and done["checking"] is False


def test_proof_file_parsing(tmp_path, monkeypatch):
    from orrery import tailnet
    monkeypatch.setenv("HOME", str(tmp_path))
    d = tmp_path / "Library" / "Group Containers" / "ABC.io.tailscale.ipn.macos"
    d.mkdir(parents=True)
    (d / "sameuserproof-41112-abcdef").write_text("")
    assert tailnet._proof() == (41112, "abcdef")


def test_manual_address_and_widget(home, monkeypatch):
    from orrery import api, tailnet
    monkeypatch.setattr(tailnet, "status", lambda port, force=False, wait=0: {"installed": True, "checking": False})
    monkeypatch.setattr(api, "_answers", lambda url: False)
    info = api._set_phone_url("my-mac.tail1234.ts.net/")
    assert info["url"] == "https://my-mac.tail1234.ts.net" and info["manual_url"]
    with pytest.raises(ValueError):
        api._set_phone_url("nonsense")
    assert api._set_phone_url("")["url"] is None


def test_widget_summary_has_no_private_fields(home):
    from orrery.widget import summary
    s = summary()
    blob = json.dumps(s)
    assert s["v"] == 1 and isinstance(s["agents"], list)
    for k in ("token", "soul", "key", "password"):
        assert k not in blob.lower() or k == "token" and '"tokens' in blob


def test_nexus_usage_needs_sign_in(home):
    from orrery.account import nexus_usage
    assert nexus_usage(refresh=True) == {"signed_in": False}


def test_nexus_usage_shapes(home, monkeypatch):
    from orrery import account
    account._USE.update(at=0.0, value=None)
    monkeypatch.setattr(account, "read_json", lambda p, default=None: {"user_id": "u1", "refresh_token": "r"})
    monkeypatch.setattr(account, "_token", lambda: "t")
    today = time.strftime("%Y-%m-%d")
    rows = {"chat_usage": [{"assistant_name": "Neodela", "count": 4}],
            "try_usage": [{"day": today, "main": 3, "extra": 1, "searches": 0}],
            "stt_usage": [{"day": today, "calls": 2, "seconds": 120}],
            "apex_usage": [{"seconds": 60, "model": "x", "created_at": today + "T10:00:00+00:00"}],
            "app_activity": [{"day": today, "source": "desktop", "version": "4.8.5", "pings": 3}],
            "user_stats": [{"device": "Mac", "data": {"chats": 10, "points": 50, "streak": 2, "bestStreak": 5}}]}
    monkeypatch.setattr(account, "_http", lambda m, path, token=None, **k: rows[path.split("/rest/v1/")[1].split("?")[0]])
    u = account.nexus_usage(refresh=True)
    assert u["today"] == {"messages": 4, "voice_s": 120, "axiom_s": 60, "active": True}
    assert u["models"][0]["name"] == "Neodela" and u["apps"][0]["source"] == "desktop"
    assert u["totals"]["points"] == 50 and u["totals"]["best_streak"] == 5 and len(u["daily"]) == 30
