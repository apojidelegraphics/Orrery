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
