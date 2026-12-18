"""0.10.0: budget guard, away mode, run history, memory viewer, model switcher, handoff board,
ring presets, Nexus alerts and the event feed. Hermes commands are faked: nothing real is paused."""
import json
import sqlite3
import time
from datetime import datetime

import pytest


@pytest.fixture()
def home(tmp_path, monkeypatch):
    h = tmp_path / ".hermes"
    for n in ("atlas", "mira"):
        p = h / "profiles" / n
        (p / "cron").mkdir(parents=True)
        (p / "memories").mkdir()
        (p / "config.yaml").write_text("model:\n  default: demo-small\n  provider: openrouter\n")
    jobs = [{"id": "j1", "name": "Morning brief", "enabled": True, "schedule": {"display": "every day 8:00"}},
            {"id": "j2", "name": "Mine, paused", "enabled": False, "state": "paused"}]
    (h / "profiles" / "atlas" / "cron" / "jobs.json").write_text(json.dumps({"jobs": jobs}))
    monkeypatch.setenv("HERMES_HOME", str(h))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    return h


@pytest.fixture()
def fake_hermes(monkeypatch):
    calls = []
    from orrery import info, guard, models
    def run(agent, *args, timeout=60):
        calls.append((agent.name,) + args)
        return True, "ok"
    monkeypatch.setattr(info, "hermes_cmd", run)
    monkeypatch.setattr(models, "hermes_cmd", run)
    return calls


def test_event_feed_cursor(home):
    from orrery import events
    assert events.feed(None)["events"] == []
    c = events.feed(None)["cursor"]
    events.add({"kind": "budget_warn", "title": "a", "body": "b"}, quiet=False)
    events.add({"kind": "away_on", "title": "c", "body": "d"}, quiet=True)
    f = events.feed(c)
    assert [e["title"] for e in f["events"]] == ["a"] and f["cursor"] == c + 2
    assert len(events.feed(c, include_quiet=True)["events"]) == 2


def test_away_pauses_only_enabled_and_resumes_only_those(home, fake_hermes):
    from orrery import guard
    a = guard.set_away(True)
    assert a["on"] and a["paused"] == {"atlas": ["j1"]}
    assert ("atlas", "cron", "pause", "j1") in fake_hermes and not any("j2" in c for c in fake_hermes)
    fake_hermes.clear()
    assert not guard.set_away(False)["on"]
    assert fake_hermes == [("atlas", "cron", "resume", "j1")]


def test_budget_pauses_over_limit_agent(home, fake_hermes, monkeypatch):
    from orrery import guard, usage
    monkeypatch.setattr(usage, "summary", lambda agents=None: {"agents": {"atlas": {"cost_today": 2.5}, "mira": {"cost_today": 0.1}}})
    guard.save_budget({"on": True, "agents": {"atlas": 2}, "pause": True})
    guard.tick(force=True)
    b = guard.budget()
    assert b["paused"] == {"atlas": ["j1"]}
    from orrery.events import recent
    assert any(e["kind"] == "budget_over" for e in recent())
    assert guard.budget_resume() == 1


def test_history_reads_executions_and_output(home):
    from orrery import history
    cron = home / "profiles" / "atlas" / "cron"
    con = sqlite3.connect(cron / "executions.db")
    con.execute("create table executions (job_id text, status text, claimed_at text, started_at text, finished_at text, error text, delivery_outcome text, scheduled_instant text)")
    t = time.time() - 3600
    iso = lambda x: datetime.fromtimestamp(x).astimezone().isoformat()
    con.execute("insert into executions values ('j1','completed',?,?,?,null,'delivered',?)", (iso(t), iso(t), iso(t + 42), iso(t)))
    con.execute("insert into executions values ('j1','failed',?,?,?,'boom',null,?)", (iso(t + 100), iso(t + 100), iso(t + 110), iso(t + 100)))
    con.commit(); con.close()
    out = cron / "output" / "j1"
    out.mkdir(parents=True)
    (out / datetime.fromtimestamp(t + 42).strftime("%Y-%m-%d_%H-%M-%S.md")).write_text("# x\n\n## Prompt\nhi\n\n## Response\nAll good today.\n")
    r = history.runs("atlas", "j1")
    assert r["summary"]["runs"] == 2 and r["summary"]["failed"] == 1
    assert any(x["error"] == "boom" for x in r["runs"])
    ok = next(x for x in r["runs"] if x["status"] == "completed")
    assert ok["output"] and "All good" in history.output("atlas", "j1", ok["output"])["text"]


def test_memory_viewer(home):
    from orrery import memory_view
    (home / "profiles" / "atlas" / "memories" / "MEMORY.md").write_text("Likes short answers\n§\nUses Obsidian\n")
    m = memory_view.agent_memory("atlas")
    assert m["files"][0]["entries"] == ["Likes short answers", "Uses Obsidian"]
    (home / "shared").mkdir()
    con = sqlite3.connect(home / "shared" / "memory_store.db")
    con.execute("create table facts (fact_id integer primary key, content text, category text, tags text, trust_score real, created_at text)")
    con.execute("insert into facts (content, category, tags, trust_score) values ('Atlas runs the morning brief','team','atlas',0.9)")
    con.commit(); con.close()
    f = memory_view.facts("morning")
    assert f["total"] == 1 and f["facts"][0]["category"] == "team"


def test_model_switcher(home, fake_hermes):
    from orrery import models
    (home / "profiles" / "atlas" / "provider_models_cache.json").write_text(json.dumps({"openrouter": {"models": ["a/one", "b/two"]}}))
    c = models.catalog()
    assert c["agents"]["atlas"] == {"model": "demo-small", "provider": "openrouter"}
    assert "a/one" in c["providers"]["openrouter"]
    models.set_model("atlas", "a/one")
    assert ("atlas", "config", "set", "model.default", "a/one") in fake_hermes
    assert list((home / "profiles" / "atlas").glob("config.yaml.bak-*"))
    with pytest.raises(ValueError):
        models.set_model("atlas", "bad model; rm -rf")


def test_handoff_move(home, monkeypatch):
    from orrery import info
    d = home / "Handoffs"
    d.mkdir()
    monkeypatch.setattr(info, "config", lambda: {"handoffs_dir": str(d)})
    (d / "H-001.md").write_text("---\nfrom: atlas\nto: mira\nstatus: open\n---\n# Check the logs\n")
    h = info.move_handoff("H-001", "declined")
    assert h.path == d / "Declined" / "H-001.md" and not (d / "H-001.md").exists()
    assert "status: declined" in h.path.read_text()
    assert info.move_handoff("H-001", "open").path == d / "H-001.md"


def test_ring_presets(home):
    from orrery import info, presets, store
    c = info.config(); c["rings"] = [{"id": "inner", "name": "Inner"}]; c["orbit"] = {"inner": ["atlas", "mira"]}
    info.save_config(c)
    r = presets.set_ring("inner", "Heads down", 60)
    assert r["agents"] == ["atlas", "mira"] and store.resolve("mira").text == "Heads down"
    presets.set_ring("inner", None)
    assert store.resolve("atlas").kind != "custom"
    assert presets.save_presets([{"text": "Lunch", "minutes": 45}, {"text": ""}]) == [{"text": "Lunch", "minutes": 45}]


def test_old_undated_log_lines_dont_count(home):
    from orrery import checkups
    (home / "shared").mkdir(exist_ok=True)
    (home / "logs").mkdir(exist_ok=True)
    (home / "shared" / "x.log").write_text("fatal: Operation not permitted\n")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    (home / "shared" / "y.log").write_text(f"{now} error: Resource deadlock avoided\n{now} ok · 2 file(s) backed up\n")
    assert checkups._recent_log_lines("Operation not permitted") == []
    assert checkups._recent_log_lines("Resource deadlock avoided") == []
    (home / "logs" / "z.log").write_text(f"{now} WARNING Resource deadlock avoided\n")
    assert len(checkups._recent_log_lines("Resource deadlock avoided")) == 1


def test_web_push_encrypts_for_the_phone_only(home, monkeypatch):
    """Round trip: what Orrery sends, the phone's keys (and only those) can open (RFC 8291 aes128gcm)."""
    import base64, json as _j, os
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from orrery import phone_push as pp
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
    ua = ec.generate_private_key(ec.SECP256R1())
    ua_pub = ua.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    auth = os.urandom(16)
    sub = {"endpoint": "https://web.push.apple.com/abc", "keys": {"p256dh": b64(ua_pub), "auth": b64(auth)}}
    blob = pp._encrypt(sub, b'{"title":"hi"}')
    salt, rs, idlen = blob[:16], blob[16:20], blob[20]
    as_pub = blob[21:21 + idlen]; ct = blob[21 + idlen:]
    shared = ua.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\x00" + ua_pub + as_pub).derive(shared)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    assert AESGCM(cek).decrypt(nonce, ct, None) == b'{"title":"hi"}\x02'
    # VAPID: signed by this computer's key, for the push service's origin
    hdr = pp._vapid(sub["endpoint"])
    jwt = hdr.split("t=")[1].split(",")[0]
    claims = _j.loads(base64.urlsafe_b64decode(jwt.split(".")[1] + "=="))
    assert claims["aud"] == "https://web.push.apple.com" and claims["sub"].startswith("https://")
    assert (home.parent / ".hermes").exists()
    # subscribe, send (faked network), forget a phone that unsubscribed
    pp.subscribe(sub, "iPhone")
    assert pp.settings()["phones"][0]["device"] == "iPhone"
    monkeypatch.setattr(pp, "_post", lambda s, d, u=False: 410)
    assert pp.send("x", "y") == 0 and pp.phones() == []


def test_costs_match_new_style_cron_sessions(home):
    """Newer Hermes names routine sessions local-… with source='cron': they're matched to the run they fall in."""
    from datetime import datetime as _dt
    from orrery import usage
    a = home / "profiles" / "atlas"
    t = time.time() - 7200
    iso = lambda x: _dt.fromtimestamp(x).astimezone().isoformat()
    con = sqlite3.connect(a / "cron" / "executions.db")
    con.execute("create table executions (job_id text, status text, claimed_at text, started_at text, finished_at text, error text, delivery_outcome text, scheduled_instant text)")
    con.execute("insert into executions values ('j1','completed',?,?,?,null,'delivered',?)", (iso(t), iso(t), iso(t + 60), iso(t)))
    con.commit(); con.close()
    s = sqlite3.connect(a / "state.db")
    s.execute("create table sessions (id text, source text, started_at real, last_activity_at real, input_tokens int, output_tokens int, estimated_cost_usd real)")
    s.execute("insert into sessions values ('local-abc','cron',?,?,1000,200,0.05)", (t + 2, t + 50))
    s.execute("insert into sessions values ('local-def','discord',?,?,500,100,0.01)", (t + 300, t + 400))
    s.commit(); s.close()
    c = usage.costs(7)
    assert [(j["id"], j["runs"], j["tokens"]) for j in c["routines"]] == [("j1", 1, 1200)]
