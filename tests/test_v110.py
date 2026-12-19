"""1.1.0: the terminal app gets Chat, Memory, Inbox, Snapshots, Away mode, models; the What's new popup everywhere."""
import asyncio
import json
import os
import stat
from pathlib import Path

from orrery import __version__, whatsnew
from orrery.tui import OrreryApp
from orrery.tui_more import WhatsNewScreen

ROOT = Path(__file__).resolve().parents[1]


def _fake_hermes(tmp_path, monkeypatch):
    b = tmp_path / "bin"
    b.mkdir()
    exe = b / "hermes"
    exe.write_text("#!/bin/sh\necho 'Hello from the fake agent'\n", encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{b}{os.pathsep}{os.environ.get('PATH', '')}")


def test_version_and_notes():
    assert whatsnew.RELEASES[0]["version"] == __version__
    for f in ("package.json", "pyproject.toml"):
        assert __version__ in (ROOT / f).read_text(encoding="utf-8")
    assert f"## {__version__}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_whatsnew_once_per_version(hermes):
    first = whatsnew.pending("tui")
    assert [r["version"] for r in first] == [__version__]
    whatsnew.mark_seen("tui")
    assert whatsnew.pending("tui") == []
    assert whatsnew.pending("app")            # each surface keeps its own
    p = whatsnew._seen_path("app")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": "1.0.0"}))
    got = [r["version"] for r in whatsnew.pending("app")]
    assert got[0] == __version__ and "1.0.1" in got and "1.0.0" not in got


def test_api_whatsnew(hermes):
    from orrery.api import _v010_get, _v010_post
    code, body = _v010_get("/api/whatsnew", {"surface": "app"})
    assert code == 200 and body["version"] == __version__ and body["pending"]
    code, _ = _v010_post("/api/whatsnew/seen", {"surface": "app"}, False)
    assert code == 200
    assert _v010_get("/api/whatsnew", {"surface": "app"})[1]["pending"] == []


def test_tui_chat_and_new_tabs(hermes, tmp_path, monkeypatch):
    _fake_hermes(tmp_path, monkeypatch)

    async def go():
        app = OrreryApp()
        async with app.run_test(size=(160, 46)) as pilot:
            await pilot.pause()
            app.action_tab("chat")
            await pilot.pause()
            lv = app.query_one("#chatlist")
            assert len(lv.children) == 1 + len(app.agents)        # Ask Orrery + each agent
            lv.index = 1
            await pilot.pause()
            assert app.chat_who == app.agents[0].name
            app.query_one("#chatin").value = "hi there"
            await pilot.press("enter")
            for _ in range(40):
                await pilot.pause(0.1)
                if not app.chat_busy:
                    break
            from orrery.chat import history
            msgs = history(app.chat_who)["messages"]
            assert msgs[0]["text"] == "hi there" and "fake agent" in msgs[-1]["text"]
            for tab in ("memory", "inbox", "snapshots", "health", "usage", "routines"):
                app.action_tab(tab)
                await pilot.pause()
            app.action_tab("snapshots")
            await pilot.pause()
            app.query_one("#snaptable").focus()
            await pilot.press("t")
            await pilot.pause()
            assert len(app._snaps) == 1
            app.action_away()
            await pilot.pause()
            from orrery.guard import away
            assert away()["on"]
            app.action_away()
            await pilot.pause()
            assert not away()["on"]
            app.force_whatsnew = True
            app._whatsnew_auto()
            await pilot.pause()
            assert isinstance(app.screen, WhatsNewScreen)
            await pilot.press("escape")
            await pilot.pause()
            assert whatsnew.pending("tui") == []
    asyncio.run(go())


def test_desktop_popup_wired():
    js = (ROOT / "renderer" / "v110.js").read_text(encoding="utf-8")
    assert "/api/whatsnew" in js and "/api/whatsnew/seen" in js
    html = (ROOT / "renderer" / "index.html").read_text(encoding="utf-8")
    assert "v110.js" in html
