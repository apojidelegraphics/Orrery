"""0.7.0: the Agents page (found agents, new agents, platforms), custom rings."""
import json
import os
import stat
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from orrery import agent_setup, orbit, platforms
from orrery.api import Handler, _save_settings, _settings, token

DISCORD_MANIFEST = """name: discord-platform
label: Discord
kind: platform
version: 1.0.0
description: >
  Discord gateway adapter.
requires_env:
  - name: DISCORD_BOT_TOKEN
    description: "Discord bot token"
    prompt: "Discord bot token"
    url: "https://discord.com/developers/applications"
    password: true
optional_env:
  - name: DISCORD_ALLOWED_USERS
    description: "Comma-separated Discord user IDs"
    prompt: "Allowed users (comma-separated)"
    password: false
  - name: DISCORD_ALLOW_ALL_USERS
    prompt: "Allow all users? (true/false)"
  - name: DISCORD_HOME_CHANNEL
    prompt: "Home channel ID"
"""


@pytest.fixture(autouse=True)
def _fresh_catalog():
    platforms._CACHE.update(at=0.0, value=None)
    yield
    platforms._CACHE.update(at=0.0, value=None)


def test_manifest_parser_reads_hermes_plugin_yaml():
    m = platforms.parse_manifest(DISCORD_MANIFEST)
    assert m["label"] == "Discord"
    names = [f["name"] for f in m["fields"]]
    assert names == ["DISCORD_BOT_TOKEN", "DISCORD_ALLOWED_USERS", "DISCORD_HOME_CHANNEL"]   # ALLOW_ALL left out
    tok = m["fields"][0]
    assert tok["required"] and tok["secret"] and tok["url"].startswith("https://")
    assert platforms.parse_manifest("name: x\nkind: tool\n") is None


def test_catalog_has_every_platform_and_prefers_installed_hermes(hermes):
    keys = [p["key"] for p in platforms.catalog()]
    assert keys[:3] == ["discord", "telegram", "slack"]
    assert {"whatsapp", "signal", "matrix", "email", "teams", "irc", "bluebubbles"} <= set(keys)
    assert all(p["source"] == "orrery" for p in platforms.catalog())
    d = hermes / "hermes-agent" / "plugins" / "platforms" / "discord"
    d.mkdir(parents=True)
    (d / "plugin.yaml").write_text(DISCORD_MANIFEST.replace("label: Discord", "label: Discord (yours)"), encoding="utf-8")
    platforms._CACHE.update(at=0.0, value=None)
    dc = platforms.get("discord")
    assert dc["source"] == "hermes" and dc["label"] == "Discord (yours)" and dc["guide"] and dc["verify"]


def test_write_env_keeps_the_rest_and_stays_private(hermes):
    home = hermes / "profiles" / "juniper"
    (home / ".env").write_text("# mine\nOPENROUTER_API_KEY=keep-me\nDISCORD_BOT_TOKEN=old\n", encoding="utf-8")
    written = platforms.write_env(home, {"DISCORD_BOT_TOKEN": "new value", "DISCORD_HOME_CHANNEL": "42"},
                                  {"DISCORD_BOT_TOKEN", "DISCORD_HOME_CHANNEL"})
    text = (home / ".env").read_text(encoding="utf-8")
    assert written == ["DISCORD_BOT_TOKEN", "DISCORD_HOME_CHANNEL"]
    assert "# mine\nOPENROUTER_API_KEY=keep-me\n" in text and 'DISCORD_BOT_TOKEN="new value"' in text and "old" not in text
    assert text.count("DISCORD_BOT_TOKEN") == 1 and "DISCORD_HOME_CHANNEL=42" in text
    if os.name != "nt":
        assert stat.S_IMODE((home / ".env").stat().st_mode) == 0o600
    with pytest.raises(ValueError):
        platforms.write_env(home, {"OPENROUTER_API_KEY": "x"}, {"DISCORD_BOT_TOKEN"})


def test_connect_needs_the_required_settings_and_copies_ids_not_tokens(hermes):
    atlas, juniper = hermes / "profiles" / "atlas", hermes / "profiles" / "juniper"
    with open(atlas / ".env", "a", encoding="utf-8") as f:
        f.write("TELEGRAM_ALLOWED_USERS=1234\nTELEGRAM_HOME_CHANNEL=-100\n")
    with pytest.raises(ValueError, match="Still needed"):
        platforms.connect(juniper, "telegram", {})
    tok = "77" + ":" + "x" * 30          # made at run time, never a real-looking token in the repo
    keys = platforms.connect(juniper, "telegram", {"TELEGRAM_BOT_TOKEN": tok}, copy_from=atlas)
    env = (juniper / ".env").read_text(encoding="utf-8")
    assert set(keys) == {"TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_USERS", "TELEGRAM_HOME_CHANNEL"}
    assert "TELEGRAM_ALLOWED_USERS=1234" in env and "fake-t" not in env      # atlas' own token never copied
    assert "telegram" in [a.platforms for a in __import__("orrery.agents", fromlist=["discover"]).discover() if a.name == "juniper"][0]


def test_verify_discord_builds_the_invite_link(monkeypatch):
    seen = {}

    def fake(url, headers=None, timeout=10):
        seen["url"], seen["auth"] = url, (headers or {}).get("Authorization", "")
        return {"id": "555", "username": "juniper"}
    monkeypatch.setattr(platforms, "_get_json", fake)
    r = platforms.verify("discord", {"DISCORD_BOT_TOKEN": "fake-token-for-tests"})
    assert r["ok"] and r["name"] == "juniper" and "client_id=555" in r["invite"] and "permissions=" in r["invite"]
    assert seen["auth"].startswith("Bot ") and seen["url"].endswith("/users/@me")
    assert platforms.verify("telegram", {"TELEGRAM_BOT_TOKEN": "nope"})["ok"] is False
    assert platforms.verify("slack", {})["ok"] is None


def test_rings_can_be_renamed_added_and_ordered(hermes):
    st = _settings()
    assert [r["name"] for r in st["rings"]] == ["Core", "Specialists", "Watch & guests"]
    st = _save_settings({"rings": [{"id": "inner", "name": "Crew"}, {"name": "Builders"}, {"name": "Builders"}, {"id": "outer", "name": "Watch"}],
                         "orbit": {"inner": ["juniper", "atlas"], "builders": ["guest"], "nope": ["x"]}})
    ids = [r["id"] for r in st["rings"]]
    assert ids[0] == "inner" and ids[1] == "builders" and ids[2] != "builders" and len(ids) == 4
    assert st["orbit"] == {"inner": ["juniper", "atlas"], "builders": ["guest"]}
    orbit.place("guest", "inner", 1)
    assert orbit.placement()["inner"] == ["juniper", "guest", "atlas"] and "builders" not in orbit.placement()
    rl = orbit.rings()
    assert orbit.ring_index("guest", 5, 6, rl, orbit.placement()) == 0
    assert orbit.ring_index("zed", 5, 6, rl, {}) == 3          # unplaced: spread inside out
    with pytest.raises(ValueError):
        orbit.clean_rings([])
    assert len(orbit.clean_rings([{"name": str(i)} for i in range(9)])) == 6


def test_found_reports_what_each_agent_still_needs(hermes):
    F = {a["name"]: a for a in agent_setup.found()}
    assert set(F) == {"atlas", "juniper", "guest"}
    a = F["atlas"]
    assert a["checks"]["platform"] and not a["checks"]["role"] and a["checks"]["orbit"]   # Auto counts as in orbit and a["total"] == 6
    assert {p["key"] for p in a["platforms"]} == {"discord", "telegram"}
    assert all("fake" not in json.dumps(p) for p in a["platforms"])          # names only, never values


def _fake_hermes(hermes, monkeypatch, calls):
    import subprocess as sp

    class R:
        returncode, stdout, stderr = 0, "", ""

    def run(args, **kw):
        calls.append(list(args))
        if args[1:3] == ["profile", "create"]:
            (hermes / "profiles" / args[3]).mkdir(parents=True)
            (hermes / "profiles" / args[3] / "SOUL.md").write_text("hermes default", encoding="utf-8")
        return R()
    monkeypatch.setattr(sp, "run", run)
    monkeypatch.setattr("orrery.util.find_exe", lambda name: "/usr/bin/hermes")
    monkeypatch.setattr("orrery.setup._hermes", lambda prof, *a: True)


def test_create_makes_a_profile_and_sets_everything_up(hermes, monkeypatch):
    calls: list = []
    _fake_hermes(hermes, monkeypatch, calls)
    lines: list = []
    name = agent_setup.create({"name": "Wren", "role": "Researcher", "clone_from": "atlas", "platform": "discord",
                               "values": {"DISCORD_BOT_TOKEN": "fake-token-for-tests", "DISCORD_ALLOWED_USERS": "9"},
                               "defaults": ["📚 Reading up", "  "], "rotate_minutes": 15, "ring": "middle"}, lines.append)
    assert name == "wren"
    create = calls[0]
    assert create[1:4] == ["profile", "create", "wren"] and "--no-alias" in create and create[create.index("--clone-from") + 1] == "atlas"
    home = hermes / "profiles" / "wren"
    assert "Wren" in (home / "SOUL.md").read_text(encoding="utf-8") and list(home.glob("SOUL.md.bak-*"))
    assert "DISCORD_BOT_TOKEN=fake-token-for-tests" in (home / ".env").read_text(encoding="utf-8")
    assert (home / "plugins" / "orrery-agent").is_dir()
    from orrery import store
    from orrery.info import config
    assert store.defaults("wren") == ["📚 Reading up"] and config()["roles"]["wren"] == "Researcher"
    assert orbit.placement()["middle"] == ["wren"]
    assert any("Discord" in l for l in lines) and not any("fake-token" in l for l in lines)
    for bad in ("atlas", "default", "Has Space", ""):
        with pytest.raises(ValueError):
            agent_setup.check_name(bad)


def test_setup_api_refuses_the_phone(hermes, monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base, h = f"http://127.0.0.1:{srv.server_address[1]}", {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"}
    try:
        def post(path, body, extra=None):
            req = urllib.request.Request(base + path, method="POST", headers={**h, **(extra or {})}, data=json.dumps(body).encode())
            try:
                return 200, json.loads(urllib.request.urlopen(req).read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        code, r = post("/api/setup/save", {"agent": "juniper", "role": "Coder", "ring": "outer"})
        assert code == 200 and r["ok"] and any("Coder" in l for l in r["lines"])
        code, r = post("/api/setup/save", {"agent": "juniper", "platform": "discord", "values": {"DISCORD_BOT_TOKEN": "x"}},
                       {"Tailscale-User-Login": "me@example.com"})
        assert code == 403
        code, r = post("/api/setup/check-name", {"name": "juniper"})
        assert code == 400 and "already" in r["error"]
        got = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/setup/agents", headers=h)).read())
        assert got["local"] and [a for a in got["agents"] if a["name"] == "juniper"][0]["ring"] == "outer"
        plats = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/platforms", headers=h)).read())
        assert plats[0]["key"] == "discord"
    finally:
        srv.shutdown()
