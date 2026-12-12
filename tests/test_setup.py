from orrery import setup, store


def test_setup_installs_plugin_and_imports(hermes, monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)     # no hermes / service managers
    msgs = []
    setup.run(say=msgs.append)
    for name in ("atlas", "juniper", "guest"):
        p = hermes / "profiles" / name / "plugins" / "orrery-agent"
        assert (p / "__init__.py").exists() and (p / "plugin.yaml").exists()
    assert store.defaults("atlas") == ["Planning", "Watching the board"]
    assert any("Restart your agents" in m for m in msgs)
    setup.remove_plugin(msgs.append)
    assert not (hermes / "profiles" / "atlas" / "plugins" / "orrery-agent").exists()


def test_live_status_switched_off_by_manifest_name(hermes, monkeypatch):
    prof = hermes / "profiles" / "atlas"
    d = prof / "plugins" / "live-status"
    d.mkdir(parents=True)
    (d / "plugin.yaml").write_text("name: live_status\nversion: 1.0\n", encoding="utf-8")
    calls = []

    def fake(profile, *args):
        calls.append(args)
        return args[-1] == "live_status"          # hermes only knows the manifest name
    monkeypatch.setattr(setup, "_hermes", fake)
    assert setup.disable_live_status(prof)
    assert calls[0] == ("plugins", "disable", "live_status")


def test_daemon_problem_hides_unconnected_status(hermes):
    import time
    from orrery import live
    from orrery.paths import orrery_home
    from orrery.util import write_json
    write_json(orrery_home() / "daemon.json", {"pid": 1, "at": time.time(), "agents": {
        "atlas": {"kind": "default", "text": "Planning", "connected": False, "error": "certificate problem"}}})
    assert live.daemon_problem() == "atlas: certificate problem"
    assert live.shown("atlas") is None or live.shown("atlas")["source"] != "orrery"
