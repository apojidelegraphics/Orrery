"""Make a pretend Hermes home with made-up agents, for screenshots and trying Orrery without a real team.

    python scripts/make-demo.py /tmp/demo/.hermes
    HERMES_ROOT=/tmp/demo/.hermes npm start
"""
import json
import random
import sqlite3
import sys
import time
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/demo/.hermes")
random.seed(4)
now = time.time()
AGENTS = {
    "atlas": ("orchestrator", "claude-opus-5-5", ["discord", "telegram"], 6),
    "mira": ("assistant", "claude-sonnet-5", ["discord", "telegram"], 5),
    "juniper": ("coding", "gpt-5.5-codex", ["discord"], 7),
    "archive": ("memory", "hermes-4-70b", ["discord"], 1),
    "wren": ("news", "claude-haiku-5", ["discord"], 9),
    "sentinel": ("security", "hermes-4-70b", ["discord"], 1.5),
    "guest": ("public · guarded", "claude-haiku-5", ["discord"], .3),
}
TITLES = ["Release notes draft", "Fix the flaky CI test", "Morning brief", "Summarise 14 feeds", "Vault tidy-up",
          "Plan the week", "Answer a question in #lounge", "Review pull request", "Check the logs", "Write a handoff"]
for name, (role, model, plats, scale) in AGENTS.items():
    d = root / "profiles" / name
    (d / "cron").mkdir(parents=True, exist_ok=True)
    env = []
    if "discord" in plats:
        env.append(f"DISCORD_BOT_TOKEN=demo-{name}")
    if "telegram" in plats:
        env.append(f"TELEGRAM_BOT_TOKEN=demo-{name}")
    (d / ".env").write_text("\n".join(env) + "\n", encoding="utf-8")
    (d / "config.yaml").write_text(f"model:\n  default: {model}\n  provider: demo\n", encoding="utf-8")
    (d / "SOUL.md").write_text(f"# {name.title()}\n\nYou are {name.title()}, the team's {role}. Keep replies short and kind.\n\n"
                               "## How you work\n- Say what you're doing with orrery_status.\n- Hand work to the right teammate.\n", encoding="utf-8")
    db = d / "state.db"
    if db.exists():
        db.unlink()
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, title TEXT, source TEXT, model TEXT, started_at REAL, ended_at REAL, "
              "last_activity_at REAL, message_count INTEGER, tool_call_count INTEGER, input_tokens INTEGER, output_tokens INTEGER, "
              "estimated_cost_usd REAL, last_activity_description TEXT)")
    for i in range(60):
        t = now - random.random() * 6.5 * 86400 if i else now - 120
        n = int(random.random() * 4000 * scale)
        c.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (f"{name}{i}", random.choice(TITLES), random.choice(plats), model, t - 600, None if i == 0 else t, t,
                   random.randint(2, 40), random.randint(0, 25), n, n // 4, n * 0.000004, "Reading files"))
    c.commit()
    c.close()
jobs = {"mira": [("1", "Morning brief", "0 7 * * *", "discord:100000000000000001,bot-chat:mira")],
        "archive": [("2", "Vault sync", "0 * * * *", "local")], "wren": [("3", "Headlines", "15 7 * * *", "discord:100000000000000002")]}
for name, js in jobs.items():
    (root / "profiles" / name / "cron" / "jobs.json").write_text(json.dumps({"jobs": [
        {"id": j, "name": n, "schedule_display": s, "enabled": True, "state": "scheduled", "deliver": dl,
         "next_run_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now + 3600 * (k + 1))), "last_status": "ok"}
        for k, (j, n, s, dl) in enumerate(js)]}), encoding="utf-8")
(root / "logs").mkdir(parents=True, exist_ok=True)
lines = []
for i in range(80):
    a = random.choice(list(AGENTS))
    lvl = random.choice(["INFO", "INFO", "INFO", "WARNING", "ERROR"])
    lines.append(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now - 3600 + i * 40)) + f",123 {lvl} gateway.discord: [{a}] handled a message in #general")
(root / "logs" / "gateway.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
(root / "orrery").mkdir(parents=True, exist_ok=True)
cfg = root / "orrery" / "config.json"
c = json.loads(cfg.read_text()) if cfg.exists() else {}
c["roles"] = {n: v[0] for n, v in AGENTS.items()}
cfg.write_text(json.dumps(c, indent=2))
st = root / "orrery" / "statuses.json"
st.write_text(json.dumps({"version": 1, "rotate_minutes": 20, "agents": {
    "atlas": {"defaults": ["Planning the week", "Three steps ahead"]}, "mira": {"defaults": ["Polishing tomorrow's briefing"]},
    "juniper": {"defaults": ["Reading the code", "Thinking in diffs"], "custom": {"text": "Deep work on the 2.0 build",
               "until": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now + 50 * 60)), "set_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now - 70 * 60))}},
    "archive": {"defaults": ["Every note in its place"]}, "wren": {"defaults": ["Covering the launch"]},
    "sentinel": {"defaults": ["Perimeter secure"]}, "guest": {"defaults": ["Come say hi in #lounge"]}}}, indent=2))
(root / "orrery" / "state").mkdir(exist_ok=True)
(root / "orrery" / "state" / "wren.json").write_text(json.dumps({"task": "Searching the web", "at": now, "source": "auto"}))
print(f"demo Hermes home ready: {root}")
