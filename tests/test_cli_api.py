import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from orrery import cli, store
from orrery.api import Handler, token


def test_cli_roundtrip(hermes, capsys):
    cli.main(["defaults", "atlas", "add", "Planning the week"])
    cli.main(["status", "atlas", "Out for lunch", "--for", "45m"])
    out = capsys.readouterr().out
    assert "Out for lunch" in out and "back to defaults" in out
    cli.main(["agents"]); out = capsys.readouterr().out
    assert "Atlas" in out and "custom" in out
    cli.main(["clear", "atlas"])
    assert store.resolve("atlas").text == "Planning the week"
    cli.main(["routines"]); assert "Morning brief" in capsys.readouterr().out
    cli.main(["doctor"]); assert "Agents found" in capsys.readouterr().out


def test_api(hermes):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        urllib.request.urlopen(base + "/api/agents")
        assert False, "should need a token"
    except urllib.error.HTTPError as e:
        assert e.code == 401
    h = {"Authorization": "Bearer " + token(), "Content-Type": "application/json"}
    r = urllib.request.urlopen(urllib.request.Request(base + "/api/status", method="POST", headers=h,
                               data=json.dumps({"agent": "juniper", "text": "Deep work", "for": "2h"}).encode()))
    assert json.loads(r.read())["text"] == "Deep work"
    agents = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/agents", headers=h)).read())
    j = next(a for a in agents if a["name"] == "juniper")
    assert j["status"]["kind"] == "custom" and "DISCORD" not in json.dumps(agents) and "fake" not in json.dumps(agents)
    srv.shutdown()


def test_daemon_once_without_network(hermes, monkeypatch):
    import asyncio
    from orrery import daemon
    monkeypatch.setattr(daemon.TelegramSync, "_call", lambda self, text: True)
    asyncio.run(daemon.run(platforms=["telegram"], once=True))
    b = daemon.heartbeat()
    assert b and "atlas" in b["agents"] and b["agents"]["atlas"]["platforms"] == ["telegram"]


def test_live_status_compat(hermes, capsys):
    import json, time
    d = hermes / "shared" / "status"; d.mkdir(parents=True, exist_ok=True)
    (d / "atlas.json").write_text(json.dumps({"task": None, "showing": "Three steps ahead", "at": time.time()}), encoding="utf-8")
    from orrery.live import legacy_active, shown
    assert legacy_active() and shown("atlas") == {"text": "Three steps ahead", "source": "live-status"}
    cli.main(["agents"]); out = capsys.readouterr().out
    assert "Three steps ahead" in out and "live-status" in out
