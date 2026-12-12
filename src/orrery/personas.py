"""Who each agent is: role (kept by Orrery), model, and its Hermes SOUL.md."""
from __future__ import annotations

import re
import shutil
import time
from typing import List, Optional

from .agents import Agent, discover, find
from .info import config, save_config

SOUL_MAX = 64_000


def _model(agent: Agent) -> Optional[str]:
    """The model from config.yaml (a tiny reader: we only need one line, no YAML library)."""
    try:
        text = (agent.home / "config.yaml").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"^model:\s*\n(?:[ \t]+.*\n)*?[ \t]+(?:default|name|model):\s*['\"]?([^'\"\n#]+)", text, re.M)
    if not m:
        m = re.search(r"^model:\s*['\"]?([^'\"\n#{]+)", text, re.M)
    return m.group(1).strip() if m and m.group(1).strip() else None


def personas() -> List[dict]:
    roles = config().get("roles") or {}
    out = []
    for a in discover():
        soul = a.home / "SOUL.md"
        try:
            text = soul.read_text(encoding="utf-8")[:SOUL_MAX]
        except OSError:
            text = ""
        out.append({"name": a.name, "title": a.title, "role": roles.get(a.name, ""), "model": _model(a),
                    "platforms": a.platforms, "soul": text, "has_soul": soul.exists(),
                    "soul_updated": soul.stat().st_mtime if soul.exists() else None})
    return out


def set_role(name: str, role: str) -> None:
    c = config()
    roles = c.get("roles") or {}
    role = " ".join(str(role).split())[:40]
    if role:
        roles[name] = role
    else:
        roles.pop(name, None)
    c["roles"] = roles
    save_config(c)


def set_soul(name: str, text: str) -> str:
    """Save an agent's SOUL.md. The previous version is kept as SOUL.md.bak-<time>."""
    a = find(name)
    if not a:
        raise ValueError("no such agent")
    if len(text) > SOUL_MAX:
        raise ValueError("SOUL.md is too long")
    p = a.home / "SOUL.md"
    if p.exists():
        shutil.copy2(p, a.home / f"SOUL.md.bak-{time.strftime('%Y%m%d-%H%M%S')}")
    tmp = p.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)
    return str(p)
