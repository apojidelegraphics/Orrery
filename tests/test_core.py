import importlib.util
import json
import time
from datetime import datetime, timedelta

import pytest

from orrery import store
from orrery.agents import discover
from orrery.durations import human_left, parse_until


def test_discover(hermes):
    a = {x.name: x for x in discover()}
    assert set(a) == {"atlas", "juniper", "guest"}
    assert a["atlas"].platforms == ["discord", "telegram"]
    assert a["atlas"].cron_jobs()[0]["name"] == "Morning brief"


def test_durations():
    now = datetime(2026, 12, 11, 16, 0)
    assert parse_until("30m", now) == now + timedelta(minutes=30)
    assert parse_until("1h30m", now) == now + timedelta(minutes=90)
    assert parse_until("tonight", now).hour == 22
    assert parse_until("6:30pm", now) == datetime(2026, 12, 11, 18, 30)
    assert parse_until("15:00", now).day == 12          # already passed -> tomorrow
    assert parse_until("", now) is None
    with pytest.raises(ValueError):
        parse_until("whenever", now)
    assert human_left(now + timedelta(minutes=108), now) == "1h 48m"


def test_priority(hermes):
    store.add_default("juniper", "Reading the code")
    store.add_default("juniper", "Thinking in diffs")
    assert store.resolve("juniper").kind == "default"
    store.set_custom("juniper", "Deep work", datetime.now() + timedelta(hours=2))
    st = store.resolve("juniper")
    assert (st.kind, st.text) == ("custom", "Deep work")
    store.set_task("juniper", "Searching the web")
    assert store.resolve("juniper").kind == "task"
    store.set_task("juniper", None)
    assert store.resolve("juniper").kind == "custom"
    # expiry falls back to defaults
    later = datetime.now() + timedelta(hours=3)
    assert store.resolve("juniper", now=later).kind == "default"
    assert store.prune_expired(later) == 1


def test_stale_task_ignored(hermes):
    store.set_task("atlas", "Old task")
    assert store.get_task("atlas", now=time.time() + store.TASK_TTL + 5) is None


def test_defaults_edit(hermes):
    store.add_default("atlas", "one"); store.add_default("atlas", "two"); store.add_default("atlas", "zero", at=0)
    assert store.defaults("atlas") == ["zero", "one", "two"]
    store.move_default("atlas", 0, 2)
    assert store.defaults("atlas") == ["one", "two", "zero"]
    store.edit_default("atlas", 1, "  TWO  ")
    store.remove_default("atlas", 0)
    assert store.defaults("atlas") == ["TWO", "zero"]
    with pytest.raises(ValueError):
        store.set_custom("atlas", "   ", None)
    assert len(store.set_custom("atlas", "x" * 300, None)["text"]) == 128


def test_rotation_is_deterministic(hermes):
    for t in ("a", "b", "c"):
        store.add_default("guest", t)
    store.set_rotate(20)
    base = datetime(2026, 12, 11, 12, 0)
    seen = [store.resolve("guest", now=base + timedelta(minutes=20 * i)).text for i in range(3)]
    assert sorted(seen) == ["a", "b", "c"]


def test_import_live_status(hermes):
    done = store.import_live_status()
    assert done == {"atlas": 2, "juniper": 1}
    assert store.load()["rotate_minutes"] == 15
    assert store.import_live_status() == {}             # doesn't clobber


def test_plugin_writes_what_core_reads(hermes, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(hermes / "profiles" / "juniper"))
    spec = importlib.util.spec_from_file_location("orrery_agent", hermes.parents[0].parent / "x.py")
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "src" / "orrery" / "agent_plugin" / "__init__.py"
    spec = importlib.util.spec_from_file_location("orrery_agent", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

    class Ctx:
        profile_name = "juniper"
        tools, hooks = {}, {}
        def register_tool(self, name, toolset, schema, fn): self.tools[name] = fn
        def register_hook(self, name, fn): self.hooks[name] = fn
    ctx = Ctx(); m.register(ctx)
    ctx.hooks["pre_tool_call"](tool_name="web_search", args={})
    assert store.resolve("juniper").text == "Searching the web"
    assert json.loads(ctx.tools["orrery_status"]({"text": "Reviewing PR #42"}))["ok"]
    ctx.hooks["pre_tool_call"](tool_name="terminal")            # agent's own status wins
    assert store.resolve("juniper").text == "Reviewing PR #42"
    ctx.hooks["on_session_end"]()
    assert store.resolve("juniper").kind != "task"
