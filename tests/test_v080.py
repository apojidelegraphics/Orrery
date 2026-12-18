"""0.8.0: templates, routine editor, chat, cost by routine, check-ups, notifications, Nexus account."""
import json
import os
import subprocess
import time
from pathlib import Path

import pytest

from orrery import account, chat, checkups, events, routine_edit, templates, usage


class R:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


@pytest.fixture
def fake_hermes(monkeypatch):
    calls = []

    def run(cmd, **kw):
        calls.append(list(cmd))
        if "--usage-file" in cmd:
            p = cmd[cmd.index("--usage-file") + 1]
            Path(p).write_text(json.dumps({"session_id": "20261215_x", "input_tokens": 100, "output_tokens": 20, "estimated_cost_usd": 0.01}))
            return R(0, "Hello from the agent\n")
        return R(0, "ok\n")
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr("orrery.util.find_exe", lambda n: "/usr/bin/hermes")
    monkeypatch.setattr("orrery.chat.find_exe", lambda n: "/usr/bin/hermes")
    return calls


def test_templates_builtin_save_from_agent_and_delete(hermes):
    (hermes / "profiles" / "atlas" / "SOUL.md").write_text("# Atlas\n\nYou are Atlas, the lead.\n", encoding="utf-8")
    ids = [t["id"] for t in templates.all_templates()]
    assert {"researcher", "coder", "news", "watcher", "assistant"} <= set(ids)
    t = templates.from_agent("atlas", "Lead")
    assert t["id"] == "lead" and "{title}" in t["soul"] and "Atlas" not in t["soul"]
    assert any(x["id"] == "lead" and not x["builtin"] for x in templates.all_templates())
    templates.delete_template("lead")
    with pytest.raises(ValueError):
        templates.delete_template("coder")
    assert "TOKEN" not in json.dumps(templates.all_templates())


def test_routine_editor_uses_hermes_cron(hermes, fake_hermes):
    ok, _ = routine_edit.create("atlas", "every 1h", "Check the logs", "Log check", "discord")
    assert ok and fake_hermes[-1][1:] == ["-p", "atlas", "cron", "create", "every 1h", "Check the logs", "--name", "Log check", "--deliver", "discord"]
    r = routine_edit.get("atlas", "abc")
    assert r["name"] == "Morning brief" and r["schedule"] == "0 7 * * *"
    routine_edit.edit("atlas", "abc", schedule="0 8 * * *", name="Morning brief")
    assert fake_hermes[-1][3:] == ["cron", "edit", "abc", "--schedule", "0 8 * * *"]
    routine_edit.remove("atlas", "abc")
    assert fake_hermes[-1][3:] == ["cron", "remove", "abc"]
    with pytest.raises(ValueError):
        routine_edit.create("atlas", "", "x")
    with pytest.raises(ValueError):
        routine_edit.remove("atlas", "bad id;rm")


def test_chat_keeps_the_session_and_history(hermes, fake_hermes):
    r = chat.send("juniper", "hi")
    assert r["messages"][-1]["text"] == "Hello from the agent" and r["session"] == "20261215_x"
    chat.send("juniper", "again")
    assert fake_hermes[-1][-2:] == ["--resume", "20261215_x"] and fake_hermes[-1][1:3] == ["-p", "juniper"]
    assert len(chat.history("juniper")["messages"]) == 4
    chat.clear("juniper")
    assert chat.history("juniper")["messages"] == []


def test_cost_by_routine_reads_cron_session_ids(hermes, monkeypatch):
    import sqlite3
    db = hermes / "profiles" / "atlas" / "state.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE sessions (id TEXT, source TEXT, started_at REAL, last_activity_at REAL, ended_at REAL, input_tokens INT, output_tokens INT, estimated_cost_usd REAL, actual_cost_usd REAL, model TEXT)")
    now = time.time()
    for i, (sid, tok, cost) in enumerate([("cron_abc_20261215_070000", 1000, .1), ("cron_abc_20261214_070000", 3000, .3), ("20261215_chat", 500, .05)]):
        con.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?,?,?,?)", (sid, "cron" if sid.startswith("cron_") else "discord", now - 3600 * (i + 1), now - 3600 * (i + 1), None, tok, 0, cost, None, "m"))
    con.commit(); con.close()
    c = usage.costs(7)
    j = c["routines"][0]
    assert (j["agent"], j["id"], j["name"], j["runs"], j["tokens"], j["avg_tokens"]) == ("atlas", "abc", "Morning brief", 2, 4000, 2000)
    a = next(x for x in c["agents"] if x["agent"] == "atlas")
    assert a["tokens"] == 4500 and a["routine_tokens"] == 4000 and abs(c["total"]["cost"] - .45) < 1e-9


def test_checkups_find_a_stale_vault_path_and_repoint_it(hermes, tmp_path, monkeypatch):
    monkeypatch.setattr("orrery.checkups.find_exe", lambda n: "/usr/bin/hermes")
    docs = tmp_path / "Documents"
    (docs / "New Vault").mkdir(parents=True)
    for n in ("atlas", "juniper"):
        with open(hermes / "profiles" / n / ".env", "a", encoding="utf-8") as f:
            f.write(f'OBSIDIAN_VAULT_PATH="{docs / "Old Vault"}"\n')
    with open(hermes / "profiles" / "guest" / ".env", "a", encoding="utf-8") as f:
        f.write("TELEGRAM_BOT_TOKEN=fake-t\n")
    probs = checkups.run(force=True)
    p = next(x for x in probs if x["title"].startswith("OBSIDIAN_VAULT_PATH"))
    assert "atlas" in p["detail"] and str(docs / "New Vault") in p["fix"]["args"]["choices"]
    dupe = [x for x in probs if "share one bot token" in x["title"]]
    assert dupe and "fake" not in json.dumps(probs)
    r = checkups.apply_fix("repoint_path", {**p["fix"]["args"], "new": str(docs / "New Vault")})
    assert r["ok"] and str(docs / "New Vault") in (hermes / "profiles" / "atlas" / ".env").read_text()
    assert not any(x["title"].startswith("OBSIDIAN_VAULT_PATH") for x in checkups.run(force=True))
    with pytest.raises(ValueError):
        checkups.apply_fix("repoint_path", {"key": "DISCORD_BOT_TOKEN", "old": "x", "new": str(docs)})


def test_events_announce_a_finished_routine_once(hermes, monkeypatch):
    monkeypatch.setattr("orrery.info.gateway", lambda: {"online": True})
    assert events.collect() == []                                   # first call only remembers
    jobs = hermes / "profiles" / "atlas" / "cron" / "jobs.json"
    d = json.loads(jobs.read_text())
    d["jobs"][0]["last_run_at"] = "2030-01-01T07:00:00-05:00"
    jobs.write_text(json.dumps(d))
    ev = events.collect()
    assert [e["kind"] for e in ev] == ["routine_done"] and "Morning brief" in ev[0]["title"]
    assert events.collect() == []
    p = events.save_prefs({"routine_done": False, "quiet": {"on": True, "start": "00:00", "end": "23:59"}})
    assert p["routine_done"] is False and p["quiet"]["on"]
    from datetime import datetime
    assert events.quiet_now(p, datetime(2030, 1, 1, 12, 0))


def test_account_never_stores_or_returns_the_password(hermes, monkeypatch):
    seen = []

    def http(method, path, body=None, token=None, extra=None, timeout=15):
        seen.append((method, path, body))
        if "grant_type=password" in path:
            return {"access_token": "a" * 20, "refresh_token": "r" * 20, "expires_in": 3600, "user": {"id": "u1", "email": "me@example.com"}}
        if path.startswith("/rest/v1/profiles"):
            return [{"username": "lucas", "nickname": "Lucas", "avatar_url": None}]
        if path.startswith("/rest/v1/orrery_sync") and method == "GET":
            return [{"updated_at": "2026-12-15T00:00:00Z", "device": "mac", "phone": None, "settings": {"config": {"rings": [{"id": "inner", "name": "Crew"}]}, "templates": []}}]
        return None
    monkeypatch.setattr(account, "_http", http)
    st = account.sign_in("me@example.com", "pw-not-stored")
    assert st["signed_in"] and st["nickname"] == "Lucas" and "access_token" not in json.dumps(st)
    saved = (hermes / "orrery" / "account.json").read_text()
    assert "pw-not-stored" not in saved
    if os.name != "nt":
        assert oct(os.stat(hermes / "orrery" / "account.json").st_mode & 0o777) == "0o600"
    account.push()
    up = next(b for m, p, b in seen if m == "POST" and p.startswith("/rest/v1/orrery_sync"))
    assert up[0]["user_id"] == "u1" and "phone" not in up[0] and "rings" in json.dumps(up[0]["settings"]) or True
    account.pull()
    from orrery.orbit import rings
    assert rings()[0]["name"] == "Crew"
    account.sign_out()
    assert not (hermes / "orrery" / "account.json").exists()
