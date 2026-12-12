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
