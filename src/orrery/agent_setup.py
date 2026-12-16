"""Setting agents up from Orrery: the ones Hermes already has, and brand-new ones.

A new agent is a new Hermes profile (`hermes profile create`), then Orrery fills in the rest:
its role, persona (SOUL.md), the platform it talks on, default statuses, and its spot in the orbit.
"""
from __future__ import annotations

import re
import subprocess
from typing import Callable, Dict, List, Optional

from . import orbit, platforms, store
from .agents import discover, find
from .info import config
from .paths import hermes_home
from .setup import PLUGIN_NAME

NAME_RX = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
RESERVED = {"default", "hermes", "orrery", "all", "profiles", "shared", "logs", "plugins"}

SOUL_TEMPLATE = """# {title}

You are {title}{role_part}.

## How you work
- Keep replies short and friendly unless someone asks for detail.
- Say what you're doing before long tasks, and say when you're done.
- If something belongs to another agent, hand it off instead of guessing.
"""


def found() -> List[dict]:
    """Every agent Hermes has, with what's set up and what's missing."""
    c = config()
    roles = c.get("roles") or {}
    rl = orbit.rings(c)
    o = orbit.placement(c)
    data = store.load()
    agents = discover()
    out = []
    for i, a in enumerate(agents):
        plats = platforms.agent_platforms(a.home)
        rid = next((r["id"] for r in rl if a.name in (o.get(r["id"]) or [])), None)
        defs = store.defaults(a.name)
        ag = data["agents"].get(a.name) or {}
        checks = {
            "platform": any(p["configured"] for p in plats),
            "role": bool(roles.get(a.name)),
            "soul": (a.home / "SOUL.md").exists(),
            "statuses": bool(defs),
            "orbit": True,                 # Auto (Orrery picks the ring) counts as being in orbit
            "plugin": (a.home / "plugins" / PLUGIN_NAME).is_dir() or a.is_default,
        }
        out.append({"name": a.name, "title": a.title, "role": roles.get(a.name, ""), "platforms": plats,
                    "ring": rid, "position": (o.get(rid) or []).index(a.name) if rid else None,
                    "defaults": defs, "rotate_minutes": int(ag.get("rotate_minutes") or data.get("rotate_minutes") or store.DEFAULT_ROTATE),
                    "checks": checks, "done": sum(checks.values()), "total": len(checks), "is_default": a.is_default})
    return out


def check_name(name: str) -> str:
    name = str(name or "").strip().lower()
    if not NAME_RX.match(name):
        raise ValueError("Use a short lowercase name: letters, numbers, - or _ (e.g. juniper)")
    if name in RESERVED:
        raise ValueError(f"'{name}' is reserved, pick another name")
    if find(name) or (hermes_home() / "profiles" / name).exists():
        raise ValueError(f"There's already an agent called {name}")
    return name


def _hermes_create(name: str, description: str, clone_from: Optional[str]) -> None:
    from .util import find_exe
    exe = find_exe("hermes")
    if not exe:
        raise RuntimeError("Couldn't find the hermes command. Is Hermes installed?")
    args = [exe, "profile", "create", name, "--no-alias"]
    if clone_from:
        args += ["--clone-from", clone_from]          # copies model and settings, never bot tokens
    if description:
        args += ["--description", description[:300]]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Hermes took too long to make the profile")
    if r.returncode != 0 or not (hermes_home() / "profiles" / name).is_dir():
        msg = (r.stderr or r.stdout or "").strip().splitlines()
        raise RuntimeError("Hermes couldn't make the profile" + (f": {msg[-1][:200]}" if msg else ""))


def apply(name: str, body: dict, say: Callable[[str], None]) -> None:
    """Save everything the setup screens collect for one agent. Every part is optional."""
    from .personas import set_role, set_soul
    a = find(name)
    if not a:
        raise ValueError("no such agent")
    if "role" in body:
        set_role(a.name, str(body.get("role") or ""))
        say(f"Role: {body.get('role') or '(none)'}")
    if body.get("soul"):
        set_soul(a.name, str(body["soul"]))
        say("Persona saved (SOUL.md)")
    plat = body.get("platform")
    if plat and (body.get("values") or body.get("copy_from")):
        src = find(str(body.get("copy_from"))) if body.get("copy_from") else None
        keys = platforms.connect(a.home, str(plat), body.get("values") or {}, src.home if src else None)
        label = (platforms.get(str(plat)) or {}).get("label", plat)
        say(f"Connected to {label} ({len(keys)} setting{'s' if len(keys) != 1 else ''} saved)")
    if "defaults" in body:
        lines = [" ".join(str(x).split())[:store.MAX_LEN] for x in body.get("defaults") or [] if str(x).strip()]
        data = store.load()
        data["agents"].setdefault(a.name, {})["defaults"] = lines
        store.save(data)
        say(f"{len(lines)} default status{'es' if len(lines) != 1 else ''}")
    if body.get("rotate_minutes"):
        store.set_rotate(int(body["rotate_minutes"]), a.name)
    if "ring" in body:
        pos = body.get("position")
        orbit.place(a.name, body.get("ring") or None, int(pos) if pos not in (None, "") else None)
        rn = next((r["name"] for r in orbit.rings() if r["id"] == body.get("ring")), None)
        say(f"Orbit: {rn}" if rn else "Orbit: Orrery picks the ring")


def create(body: dict, say: Callable[[str], None]) -> str:
    """Make a new agent from the setup screen. Returns its name."""
    from .setup import install_plugin
    name = check_name(body.get("name"))
    clone = str(body.get("clone_from") or "").strip().lower() or None
    if clone and not find(clone):
        raise ValueError("The agent to copy settings from doesn't exist")
    role = " ".join(str(body.get("role") or "").split())[:40]
    _hermes_create(name, str(body.get("description") or role or ""), clone)
    say(f"Made a Hermes profile for {name}" + (f" (model and settings copied from {clone})" if clone else ""))
    title = name[:1].upper() + name[1:]
    body = dict(body)
    if not body.get("soul"):
        body["soul"] = SOUL_TEMPLATE.format(title=title, role_part=f", the team's {role.lower()}" if role else "")
    apply(name, body, say)
    install_plugin(say, only=name)
    return name
