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
