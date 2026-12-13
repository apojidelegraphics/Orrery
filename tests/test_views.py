import sqlite3
import time

from orrery import logs, personas, store, usage


def test_usage_reads_state_db(hermes):
    db = hermes / "profiles" / "atlas" / "state.db"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE sessions (id TEXT, started_at REAL, last_activity_at REAL, input_tokens INT, output_tokens INT, model TEXT)")
    now = time.time()
    c.execute("INSERT INTO sessions VALUES ('a', ?, ?, 1000, 250, 'demo-model')", (now - 60, now - 30))
    c.execute("INSERT INTO sessions VALUES ('b', ?, ?, 99, 1, 'demo-model')", (now - 30 * 86400, now - 30 * 86400))
    c.commit()
    c.close()
    s = usage.summary()
    assert s["agents"]["atlas"]["today"] == 1250 and s["agents"]["atlas"]["model"] == "demo-model"
    assert s["agents"]["juniper"]["today"] == 0


def test_logs_redact_secrets():
    # Made-up values, assembled at run time so secret scanners don't mistake this file for a leak.
    discord_like = "M" + "TIzNDU2Nzg5MDEyMzQ1Njc4" + "." + "GhIjKl" + "." + "abcdefghijklmnopqrstuvwxyz0123456"
    telegram_like = "123456789" + ":" + "AAbbCCddEEffGGhhIIjjKKllMMnnOOppQQr"
    key_like = "sk" + "-" + "abcdefghijklmnopqrstuvwx"
    out = logs.redact(f"token={discord_like} key {key_like} bot {telegram_like}")
    assert "TIzNDU2" not in out and "abcdefghijklmnop" not in out and "AAbbCC" not in out


def test_presence_goes_idle_after_quiet(hermes):
    store.set_presence_settings(idle_after=10)
    store.set_task("atlas", "Searching the web")
    assert store.presence("atlas") == "online"
    store.set_task("atlas", None)
    assert store.presence("atlas") == "online"                     # just finished: still "working" for a while
    assert store.presence("atlas", now=time.time() + 11 * 60) == "idle"
    assert store.presence("juniper") == "idle"                     # never active


def test_persona_role_and_soul(hermes):
    personas.set_role("atlas", "orchestrator")
    personas.set_soul("atlas", "# Atlas\nBe brief.")
    personas.set_soul("atlas", "# Atlas\nBe very brief.")
    p = {x["name"]: x for x in personas.personas()}["atlas"]
    assert p["role"] == "orchestrator" and "very brief" in p["soul"]
    assert list((hermes / "profiles" / "atlas").glob("SOUL.md.bak-*"))


def test_plan_limits_from_hermes_usage(hermes, monkeypatch, tmp_path):
    import json as _json
    from orrery import limits, util
    doc = {"provider": "nous", "title": "Nous credits", "plan": "Hermes Plus", "fetched_at": "2026-12-12T03:00:00",
           "windows": [{"label": "Today", "used_percent": 26.0, "resets_at": "2026-12-12T15:00:00", "detail": None}],
           "details": ["Top-up credits: $10.00", "Top up via /billing topup"], "unavailable_reason": None}

    class R:
        returncode, stdout, stderr = 0, _json.dumps(doc), ""
    monkeypatch.setattr(util, "find_exe", lambda name: "/usr/bin/hermes")
    monkeypatch.setattr(limits.subprocess, "run", lambda *a, **k: R())
    out = limits.plan_limits(refresh=True)
    assert out["ok"] and out["plan"] == "Hermes Plus" and out["windows"][0]["used_percent"] == 26.0
    assert out["details"] == [{"label": "Top-up credits", "value": "$10.00"}]


def test_daemon_uses_hermes_bridge_when_ready(hermes):
    import asyncio
    import json as _json
    from orrery import daemon
    from orrery.paths import orrery_home
    from orrery.util import write_json
    for n in ("atlas", "juniper", "guest"):
        write_json(orrery_home() / "state" / f"{n}.bridge.json", {"at": time.time(), "ready": True, "shown": None, "error": None})
    asyncio.run(daemon.run(once=True, platforms=["discord"]))
    beat = _json.loads((orrery_home() / "daemon.json").read_text(encoding="utf-8"))
    assert all(a.get("via") == "hermes" and a["presence"] in ("online", "idle") for a in beat["agents"].values())


def test_plugin_bridge_sets_presence_on_hermes_connection(hermes, monkeypatch):
    import asyncio
    import enum
    import json as _json
    import sys
    import threading
    import types
    from orrery.paths import orrery_home
    from orrery.util import write_json
    import orrery.agent_plugin as plugin

    fake = types.ModuleType("discord")

    class Status(enum.Enum):
        online = "online"
        idle = "idle"
        dnd = "dnd"
        invisible = "invisible"

    class CustomActivity:
        def __init__(self, name):
            self.name = name

    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()

    class Client:
        def __init__(self, tok):
            self.http = types.SimpleNamespace(token=tok)
            self.loop = loop
            self.calls = []

        def is_closed(self):
            return False

        def is_ready(self):
            return True

        async def change_presence(self, activity=None, status=None):
            self.calls.append((activity.name if activity else None, status.value))

    fake.Status, fake.CustomActivity, fake.Client = Status, CustomActivity, Client
    monkeypatch.setitem(sys.modules, "discord", fake)
    other = Client("someone-else")                                   # another bot in the same process
    mine = Client("fake-j")                                          # juniper's token from conftest
    write_json(orrery_home() / "daemon.json", {"pid": 1, "at": time.time(), "agents": {
        "juniper": {"text": "Reading the code", "presence": "idle"}}})
    b = plugin._Bridge("juniper")
    b.step()
    assert mine.calls == [("Reading the code", "idle")] and other.calls == []
    rep = _json.loads((orrery_home() / "state" / "juniper.bridge.json").read_text(encoding="utf-8"))
    assert rep["ready"] and rep["shown"] == ["Reading the code", "idle"]
    b.step()
    assert len(mine.calls) == 1                                      # unchanged: no extra update
    loop.call_soon_threadsafe(loop.stop)


def test_gateway_from_state_file(hermes):
    import json as _json
    from datetime import datetime, timezone
    from orrery import info
    info._GW.update(at=0, value=None)
    (hermes / "gateway_state.json").write_text(_json.dumps({
        "gateway_state": "running", "updated_at": datetime.now(timezone.utc).isoformat(),
        "start_time": int((time.time() - 3 * 3600 - 600) * 100)}), encoding="utf-8")
    g = info.gateway()
    assert g["online"] is True and g["detail"] == "3h 10m"


def test_hermes_python_only_accepts_python(tmp_path):
    from orrery import limits
    sh = tmp_path / "hermes"
    sh.write_text("#!/bin/sh\necho hi\n")
    assert limits.hermes_python(str(sh)) is None
    import sys
    py = tmp_path / "hermes2"
    py.write_text(f"#!{sys.executable}\nprint('hi')\n")
    assert limits.hermes_python(str(py)) == sys.executable


def test_deliver_label():
    from orrery.info import deliver_label
    assert deliver_label("discord:1580215172557963499,bot-chat:effie") == "Discord …3499 · bot chat (effie)"
    assert deliver_label("local") == "saved locally"


def test_routine_action_checks_input(hermes, monkeypatch):
    import pytest
    from orrery import info
    from orrery.agents import find
    calls = []
    monkeypatch.setattr(info, "hermes_cmd", lambda agent, *a, **k: (calls.append(a), (True, "ok"))[1])
    assert info.routine_action(find("atlas"), "abc", "run") == (True, "ok")
    assert calls == [("cron", "run", "abc")]
    with pytest.raises(ValueError):
        info.routine_action(find("atlas"), "abc; rm -rf", "run")
    with pytest.raises(ValueError):
        info.routine_action(find("atlas"), "abc", "remove")


def test_beacons_from_inside_hermes(hermes):
    import json as _json
    from orrery import info, limits
    from orrery.paths import orrery_home
    d = orrery_home() / "state"
    d.mkdir(parents=True, exist_ok=True)
    (d / "_gateway.json").write_text(_json.dumps({"at": time.time(), "pid": 1, "started": time.time() - 7200}))
    (d / "_plan_limits.json").write_text(_json.dumps({"_at": time.time(), "plan": "Hermes Plus",
        "windows": [{"label": "Today", "used_percent": 26}], "details": ["Top-up credits: $10.00"], "spend_cap": {"cap": 1000, "spent": 0}}))
    info._GW.update(at=0, value=None)
    assert info.gateway()["online"] is True and info.gateway()["detail"].startswith("2h")
    L = limits.plan_limits(refresh=True)
    assert L["ok"] and L["plan"] == "Hermes Plus" and L["spend_cap"]["cap"] == 1000.0


def test_activity_lists_recent_sessions(hermes):
    import sqlite3
    from orrery import activity
    c = sqlite3.connect(hermes / "profiles" / "juniper" / "state.db")
    c.execute("CREATE TABLE sessions (id TEXT, title TEXT, source TEXT, started_at REAL, ended_at REAL, last_activity_at REAL, message_count INT, input_tokens INT, output_tokens INT)")
    c.execute("INSERT INTO sessions VALUES ('s1', 'Fix the build', 'discord', ?, NULL, ?, 12, 900, 100)", (time.time() - 300, time.time() - 60))
    c.commit()
    c.close()
    r = activity.recent()
    assert r[0]["agent"] == "juniper" and r[0]["title"] == "Fix the build" and r[0]["live"] and r[0]["tokens"] == 1000


def test_api_ping_and_phone_key_header(hermes):
    import json as _json
    import socket
    import urllib.error
    import urllib.request
    from orrery import api
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = api.serve_background(port)
    try:
        base = f"http://127.0.0.1:{port}"
        assert _json.loads(urllib.request.urlopen(base + "/api/ping").read())["orrery"] is True
        req = urllib.request.Request(base + "/api/version", headers={"X-Orrery-Key": api.token()})
        assert "version" in _json.loads(urllib.request.urlopen(req).read())
        bad = urllib.request.Request(base + "/api/version", headers={"X-Orrery-Key": "nope-1234"})
        try:
            urllib.request.urlopen(bad)
            assert False
        except urllib.error.HTTPError as e:
            body = _json.loads(e.read())
            assert e.code == 401 and "1234" in body["why"] and api.token()[-4:] not in body["why"].replace("1234", "")
    finally:
        srv.shutdown()


def test_phone_key_is_typeable_and_can_be_replaced(hermes):
    import re
    from orrery import api
    k = api.token()
    assert re.fullmatch(r"([a-z2-9]{4}-){5}[a-z2-9]{4}", k) and not set("01ilo") & set(k.replace("-", ""))
    k2 = api.rotate_token()
    assert k2 != k and api.token() == k2
