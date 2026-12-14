"""Find the agents (Hermes profiles) and what they're connected to."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .paths import hermes_home
from .util import read_env, read_json

# Platform -> env keys that mean "this agent is connected there".
PLATFORM_KEYS: Dict[str, tuple] = {
    "discord": ("DISCORD_BOT_TOKEN",),
    "telegram": ("TELEGRAM_BOT_TOKEN",),
    "slack": ("SLACK_BOT_TOKEN",),
    "imessage": ("BLUEBUBBLES_SERVER_URL", "BLUEBUBBLES_PASSWORD"),
    "whatsapp": ("WHATSAPP_ENABLED", "WHATSAPP_CLOUD_TOKEN"),
    "signal": ("SIGNAL_ACCOUNT", "SIGNAL_HTTP_URL"),
    "matrix": ("MATRIX_ACCESS_TOKEN",),
    "email": ("EMAIL_ADDRESS",),
}
SHORT = {"discord": "DC", "telegram": "TG", "slack": "SL", "imessage": "iM", "whatsapp": "WA",
         "signal": "SG", "matrix": "MX", "email": "EM"}


@dataclass
class Agent:
    name: str
    home: Path
    platforms: List[str] = field(default_factory=list)
    is_default: bool = False

    @property
    def title(self) -> str:
        return self.name[:1].upper() + self.name[1:]

    def env(self) -> dict:
        """Secrets live here. Never print or log the values."""
        return read_env(self.home / ".env")

    def cron_jobs(self) -> list:
        data = read_json(self.home / "cron" / "jobs.json", default=None)
        if isinstance(data, dict):
            data = data.get("jobs", list(data.values()) if all(isinstance(v, dict) for v in data.values()) else [])
        return data if isinstance(data, list) else []


ALIASES = {"bluebubbles": "imessage", "whatsapp_cloud": "whatsapp"}


def _platforms(env: dict) -> List[str]:
    out = []
    for plat, keys in PLATFORM_KEYS.items():
        if any(env.get(k) for k in keys):
            out.append(plat)
    try:                                   # every other platform Hermes knows (IRC, Teams, LINE, ...)
        from .platforms import catalog
        for p in catalog():
            key = ALIASES.get(p["key"], p["key"])
            req = [f["name"] for f in p["fields"] if f["required"]]
            if key not in out and req and all(env.get(n) for n in req):
                out.append(key)
    except Exception:
        pass
    return out


def discover(home: Optional[Path] = None) -> List[Agent]:
    """Every profile under <hermes home>/profiles, plus the default home if it has a bot."""
    root = home or hermes_home()
    agents: List[Agent] = []
    prof = root / "profiles"
    if prof.is_dir():
        for d in sorted(prof.iterdir()):
            if d.is_dir() and not d.name.startswith(".") and any((d / f).exists() for f in (".env", "config.yaml", "SOUL.md")):
                agents.append(Agent(d.name, d, _platforms(read_env(d / ".env"))))
    env = read_env(root / ".env")
    plats = _platforms(env)
    if plats and not any(a.home == root for a in agents):
        agents.insert(0, Agent("default", root, plats, is_default=True))
    return agents


def find(name: str, home: Optional[Path] = None) -> Optional[Agent]:
    name = name.lower()
    for a in discover(home):
        if a.name.lower() == name:
            return a
    return None
