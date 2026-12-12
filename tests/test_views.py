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
