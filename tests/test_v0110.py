"""0.11: delivery_queued isn't a failure, health scores, routine chains, memory flags + conflicts,
inbox, snapshots, display link, Ask Orrery context."""
import json
import sqlite3
import time
import zipfile
from datetime import datetime

import pytest


@pytest.fixture()
def home(tmp_path, monkeypatch):
    h = tmp_path / ".hermes"
    for n in ("atlas", "mira"):
        p = h / "profiles" / n
        (p / "cron").mkdir(parents=True)
        (p / "memories").mkdir()
        (p / "config.yaml").write_text("model:\n  default: demo\n")
        (p / ".env").write_text("DISCORD_BOT_TOKEN=xyz\n")
        (p / "SOUL.md").write_text(f"# {n}\n")
    (h / "profiles" / "atlas" / "cron" / "jobs.json").write_text(json.dumps({"jobs": [
        {"id": "p1", "name": "System check", "enabled": True, "last_status": "delivery_queued"},
        {"id": "c1", "name": "Headlines", "enabled": True}]}))
    monkeypatch.setenv("HERMES_HOME", str(h))
    monkeypatch.setenv("HOME", str(tmp_path))
    return h


@pytest.fixture()
def calls(monkeypatch):
    got = []
    from orrery import info, chains, inbox
    def run(agent, *args, timeout=60):
        got.append((agent.name,) + args)
        return True, "ok"
    for m in (info, chains, inbox):
        monkeypatch.setattr(m, "hermes_cmd", run)
    return got


def iso(t):
    return datetime.fromtimestamp(t).astimezone().isoformat()


def test_delivery_queued_is_not_a_failure(home):
    from orrery.info import routine_ok, routines, status_words
    assert routine_ok("delivery_queued") and not routine_ok("error") and not routine_ok("delivery_failed")
    assert "gateway" in status_words("delivery_queued")
    from orrery import widget
    widget._CACHE.update(at=0, value=None) if hasattr(widget, "_CACHE") else None
    assert all(r.last_status != "error" for r in routines())


def test_chain_runs_child_after_parent_and_gives_schedule_back(home, calls):
    from orrery import chains
    db = home / "profiles" / "atlas" / "cron" / "executions.db"
    con = sqlite3.connect(db)
    con.execute("create table executions (job_id text, status text, claimed_at text, started_at text, finished_at text)")
    t = time.time() - 3600
    con.execute("insert into executions values ('p1','completed',?,?,?)", (iso(t), iso(t), iso(t + 30)))
    con.commit()
    x = chains.add("atlas", "p1", "atlas", "c1", "ok")
    assert ("atlas", "cron", "pause", "c1") in calls and x["held"]
    assert chains.tick() == 0                      # the run before the rule existed doesn't count
    con.execute("insert into executions values ('p1','completed',?,?,?)", (iso(t + 600), iso(t + 600), iso(t + 660)))
    con.commit(); con.close()
    assert chains.tick() == 1
    time.sleep(0.3)
    assert ("atlas", "cron", "run", "c1") in calls
    assert chains.log_items()[-1]["ok"]
    with pytest.raises(ValueError):
        chains.add("atlas", "c1", "atlas", "p1")    # a loop
    chains.remove(x["id"])
    assert ("atlas", "cron", "resume", "c1") in calls


def test_health_scores(home, monkeypatch):
    from orrery import healthscore
    db = home / "profiles" / "atlas" / "cron" / "executions.db"
    con = sqlite3.connect(db)
    con.execute("create table executions (job_id text, status text, started_at text)")
    t = time.time() - 3600
    for st in ("completed", "completed", "failed", "failed"):
        con.execute("insert into executions values ('p1',?,?)", (st, iso(t)))
    con.commit(); con.close()
    s = healthscore.scores(force=True)
    assert s["atlas"]["score"] == 80 and "2 of 4" in s["atlas"]["why"][0]
    assert s["mira"]["score"] == 100 and s["mira"]["grade"] == "good"


def test_memory_flag_makes_a_handoff_and_conflicts(home, monkeypatch):
    from orrery import info, memory_view
    d = home / "Handoffs"; d.mkdir()
    monkeypatch.setattr(info, "config", lambda: {"handoffs_dir": str(d)})
    (home / "profiles" / "plutarch" / "memories").mkdir(parents=True)
    (home / "profiles" / "plutarch" / "config.yaml").write_text("model: x\n")
    (home / "shared").mkdir()
    con = sqlite3.connect(home / "shared" / "memory_store.db")
    con.execute("create table facts (fact_id integer primary key, content text, category text, tags text, trust_score real)")
    con.execute("insert into facts (content, category) values ('Nexus 4.9.0 release is due Dec 15 2026 with all plans','project')")
    con.execute("insert into facts (content, category) values ('Nexus 4.9.0 release is due Dec 20 2026 with all plans','project')")
    con.commit(); con.close()
    c = memory_view.conflicts()
    assert c and {c[0]["a"]["id"], c[0]["b"]["id"]} == {1, 2}
    r = memory_view.flag_fact(1, "outdated", "it slipped")
    card = list(d.glob("H-*.md"))[0].read_text()
    assert "to: plutarch" in card and "#1 is out of date" in card and "it slipped" in card and r["flag"]["kind"] == "outdated"


def test_inbox_reads_conversations_and_replies(home, calls):
    from orrery import inbox
    s = sqlite3.connect(home / "profiles" / "atlas" / "state.db")
    s.execute("create table sessions (id text, source text, chat_id text, chat_type text, thread_id text, display_name text, started_at real, last_activity_at real)")
    s.execute("create table messages (id integer primary key, session_id text, role text, content text, timestamp real)")
    now = time.time()
    s.execute("insert into sessions values ('s1','discord','1234','group','','Hub / #team',?,?)", (now - 60, now - 30))
    s.execute("insert into messages (session_id, role, content, timestamp) values ('s1','user','hey atlas, status?',?)", (now - 40,))
    s.commit(); s.close()
    c = inbox.conversations()
    assert c[0]["message"] == "hey atlas, status?" and not c[0]["answered"] and c[0]["where"] == "Hub / #team"
    inbox.reply("atlas", "discord", "1234", "", "On it!")
    assert calls[-1] == ("atlas", "send", "--to", "discord:1234", "On it!")
    with pytest.raises(ValueError):
        inbox.reply("atlas", "discord", "12 34; rm", "", "x")


def test_snapshots_never_hold_secrets_and_restore(home):
    from orrery import snapshots
    s = snapshots.take("test")
    with zipfile.ZipFile(home / "orrery" / "snapshots" / s["name"]) as z:
        names = z.namelist()
    assert "profiles/atlas/SOUL.md" in names and not any(".env" in n for n in names)
    (home / "profiles" / "atlas" / "SOUL.md").write_text("# changed\n")
    assert [c["file"] for c in snapshots.changes(s["name"])] == ["profiles/atlas/SOUL.md"]
    r = snapshots.restore(s["name"])
    assert (home / "profiles" / "atlas" / "SOUL.md").read_text() == "# atlas\n" and r["backup"].endswith("-auto.zip")


def test_display_link_is_read_only(home):
    from orrery import display
    assert not display.key_ok("dk_x")
    st = display.save({"shared": True, "title": "Apoji HQ"})
    assert st["key"].startswith("dk_") and display.key_ok(st["key"])
    old = st["key"]
    assert not display.key_ok(old) or display.save({"new_key": True})["key"] != old
    display.save({"shared": False})
    assert not display.key_ok(display.settings()["key"] or old)


def test_ask_context_has_routines_and_no_secrets(home):
    from orrery import ask
    ctx = ask.context()
    assert "System check" in ctx and "xyz" not in ctx and "DISCORD_BOT_TOKEN" not in ctx
