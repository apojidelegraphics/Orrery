import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture
def hermes(tmp_path, monkeypatch):
    root = tmp_path / ".hermes"
    for name, env in (("atlas", "DISCORD_BOT_TOKEN=fake-a\nTELEGRAM_BOT_TOKEN=fake-t\n"),
                      ("juniper", "DISCORD_BOT_TOKEN=fake-j\n"), ("guest", "DISCORD_BOT_TOKEN=fake-g\n")):
        d = root / "profiles" / name
        (d / "cron").mkdir(parents=True)
        (d / ".env").write_text(env, encoding="utf-8")
    jobs = {"jobs": [{"id": "abc", "name": "Morning brief", "schedule": {"display": "0 7 * * *"},
                      "schedule_display": "0 7 * * *", "enabled": True, "state": "scheduled",
                      "next_run_at": "2030-01-01T07:00:00-05:00", "last_status": "ok", "deliver": "discord"}]}
    (root / "profiles" / "atlas" / "cron" / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
    (root / "shared").mkdir(parents=True)
    (root / "shared" / "live-status.json").write_text(json.dumps(
        {"rotate_minutes": 15, "idle": {"atlas": ["Planning", "Watching the board"], "juniper": ["Reading the code"]}}), encoding="utf-8")
    monkeypatch.setenv("HERMES_ROOT", str(root))
    monkeypatch.delenv("ORRERY_HOME", raising=False)
    monkeypatch.delenv("HERMES_HOME", raising=False)
    return root
