"""Agent templates: a role, persona, default statuses and orbit spot to start a new agent from.

Built-in starters ship with Orrery; your own are saved in ~/.hermes/orrery/templates/ (and follow your
Nexus account when you sync). Templates never hold tokens or platform settings.
"""
from __future__ import annotations

import re
from typing import List

from .paths import orrery_home
from .util import read_json, write_json

BUILTIN = [
    {"id": "researcher", "name": "Researcher", "role": "Researcher", "ring": "middle", "builtin": True,
     "description": "Finds sources, reads them and reports back with links.",
     "defaults": ["📚 Reading up", "🔎 Digging into sources", "☕ Between searches"],
     "soul": "# {title}\n\nYou are {title}, the team's researcher.\n\n## How you work\n- Search widely, then read the best sources properly.\n- Answer with the key points first, then the sources as links.\n- Say how sure you are, and what you couldn't find.\n"},
    {"id": "coder", "name": "Coder", "role": "Coder", "ring": "middle", "builtin": True,
     "description": "Writes and fixes code, runs the tests, explains the change.",
     "defaults": ["🛠 Building something", "🐛 Squashing bugs", "🧪 Running the tests"],
     "soul": "# {title}\n\nYou are {title}, the team's coder.\n\n## How you work\n- Read the code before changing it.\n- Make the smallest change that fixes the problem, then run the tests.\n- Explain what you changed and why in a few lines.\n- Never push, deploy or delete without asking first.\n"},
    {"id": "news", "name": "News", "role": "News", "ring": "outer", "builtin": True,
     "description": "Morning headlines and a short reel of what matters.",
     "defaults": ["📰 Reading the news", "🗞 Picking today's headlines", "☕ Quiet for now"],
     "soul": "# {title}\n\nYou are {title}, the team's news desk.\n\n## How you work\n- Short headlines first, one line each, with a link.\n- Group by topic. Skip anything older than a day unless asked.\n- No opinions unless someone asks for one.\n"},
    {"id": "watcher", "name": "Watcher", "role": "Ops & monitoring", "ring": "outer", "builtin": True,
     "description": "Checks systems, logs and jobs, and flags problems early.",
     "defaults": ["🛰 On watch", "📈 Checking the dashboards", "🧰 Tidying up logs"],
     "soul": "# {title}\n\nYou are {title}, the team's watcher.\n\n## How you work\n- Check systems, logs and scheduled jobs, and report what changed.\n- Lead with problems, then what's fine. Be specific: what, where, since when.\n- Suggest a fix, but don't change anything yourself unless asked.\n"},
    {"id": "assistant", "name": "Assistant", "role": "Assistant", "ring": "inner", "builtin": True,
     "description": "A friendly all-rounder for everyday questions and reminders.",
     "defaults": ["👋 Say hi any time", "☕ Between tasks", "🌙 Quiet for now"],
     "soul": "# {title}\n\nYou are {title}, a friendly assistant.\n\n## How you work\n- Keep replies short and warm.\n- Ask one question when something is unclear.\n- Hand things to a teammate when they fit better.\n"},
]


def _dir():
    d = orrery_home() / "templates"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "template"


def user_templates() -> List[dict]:
    out = []
    for p in sorted(_dir().glob("*.json")):
        t = read_json(p, default=None)
        if isinstance(t, dict) and t.get("name"):
            t["id"], t["builtin"] = p.stem, False
            out.append(t)
    return out


def all_templates() -> List[dict]:
    return [dict(t) for t in BUILTIN] + user_templates()


def _clean(t: dict) -> dict:
    name = " ".join(str(t.get("name") or "").split())[:40]
    if not name:
        raise ValueError("Give the template a name")
    return {"name": name, "role": " ".join(str(t.get("role") or "").split())[:40],
            "description": " ".join(str(t.get("description") or "").split())[:200],
            "soul": str(t.get("soul") or "")[:64000], "ring": str(t.get("ring") or "")[:24],
            "defaults": [" ".join(str(x).split())[:128] for x in (t.get("defaults") or []) if str(x).strip()][:30],
            "rotate_minutes": int(t.get("rotate_minutes") or 20)}


def save_template(t: dict) -> dict:
    t = _clean(t)
    tid = _slug(t["name"])
    if tid in {b["id"] for b in BUILTIN}:
        tid += "-mine"
    write_json(_dir() / f"{tid}.json", t)
    return dict(t, id=tid, builtin=False)


def from_agent(agent: str, name: str) -> dict:
    """Save an agent's role, persona (with its name swapped for {title}), statuses and ring as a template."""
    from . import orbit, store
    from .agents import find
    from .info import config
    a = find(agent)
    if not a:
        raise ValueError("no such agent")
    try:
        soul = (a.home / "SOUL.md").read_text(encoding="utf-8")
    except OSError:
        soul = ""
    soul = re.sub(rf"\b{re.escape(a.title)}\b", "{title}", soul)
    rid = next((r["id"] for r in orbit.rings() if a.name in (orbit.placement().get(r["id"]) or [])), "")
    st = store.load()
    ag = st["agents"].get(a.name) or {}
    return save_template({"name": name or a.title, "role": (config().get("roles") or {}).get(a.name, ""),
                          "description": f"Made from {a.title}", "soul": soul, "ring": rid,
                          "defaults": ag.get("defaults", []), "rotate_minutes": ag.get("rotate_minutes") or st.get("rotate_minutes") or 20})


def delete_template(tid: str) -> None:
    if not re.fullmatch(r"[a-z0-9-]{1,48}", tid or ""):
        raise ValueError("bad template id")
    p = _dir() / f"{tid}.json"
    if not p.exists():
        raise ValueError("Built-in templates can't be deleted" if tid in {b["id"] for b in BUILTIN} else "no such template")
    p.unlink()
