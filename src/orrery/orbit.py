"""The orbit: your rings (how many, and what they're called) and where each agent sits on them.

Kept in config.json:
  "rings": [{"id": "inner", "name": "Core"}, ...]       inner to outer, 1-6 rings
  "orbit": {"inner": ["atlas", "mira"], ...}             agents on each ring, in order around it
Older configs only had the three fixed rings (inner/middle/outer); those keep working as they are.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from .info import config, save_config

DEFAULT_RINGS = [{"id": "inner", "name": "Core"}, {"id": "middle", "name": "Specialists"},
                 {"id": "outer", "name": "Watch & guests"}]
MAX_RINGS = 6
NAME_MAX = 24


def rings(c: Optional[dict] = None) -> List[dict]:
    c = config() if c is None else c
    r = c.get("rings")
    if isinstance(r, list) and r:
        out = [{"id": str(x.get("id")), "name": str(x.get("name") or "Ring")[:NAME_MAX]} for x in r
               if isinstance(x, dict) and x.get("id")]
        if out:
            return out[:MAX_RINGS]
    return [dict(x) for x in DEFAULT_RINGS]


def placement(c: Optional[dict] = None) -> Dict[str, List[str]]:
    c = config() if c is None else c
    ids = {r["id"] for r in rings(c)}
    o = c.get("orbit") or {}
    return {k: [str(n) for n in (v or [])] for k, v in o.items() if k in ids}


def _slug(name: str, taken: set) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "ring"
    s, n = base[:20], 2
    while s in taken:
        s, n = f"{base[:17]}-{n}", n + 1
    return s


def clean_rings(given: list) -> List[dict]:
    """Rings from the app: keep known ids, make ids for new ones, 1-6 rings, names trimmed."""
    out: List[dict] = []
    taken: set = set()
    for x in given or []:
        if not isinstance(x, dict):
            continue
        name = " ".join(str(x.get("name") or "").split())[:NAME_MAX] or f"Ring {len(out) + 1}"
        rid = str(x.get("id") or "").strip()
        if not re.match(r"^[a-z0-9-]{1,24}$", rid) or rid in taken:
            rid = _slug(name, taken)
        taken.add(rid)
        out.append({"id": rid, "name": name})
        if len(out) >= MAX_RINGS:
            break
    if not out:
        raise ValueError("keep at least one ring")
    return out


def clean_orbit(given: dict, ring_list: List[dict]) -> Dict[str, List[str]]:
    ids = [r["id"] for r in ring_list]
    seen: set = set()
    out: Dict[str, List[str]] = {}
    for rid in ids:
        names = []
        for n in (given or {}).get(rid) or []:
            n = str(n).strip().lower()
            if n and n not in seen:
                seen.add(n)
                names.append(n)
        if names:
            out[rid] = names
    return out


def place(agent: str, ring_id: Optional[str], position: Optional[int] = None) -> Dict[str, List[str]]:
    """Put one agent on a ring (None = let Orrery choose), at `position` around it (None = at the end)."""
    c = config()
    rl = rings(c)
    o = placement(c)
    agent = agent.lower()
    for k in list(o):
        o[k] = [n for n in o[k] if n != agent]
    if ring_id:
        if ring_id not in {r["id"] for r in rl}:
            raise ValueError("no such ring")
        lst = o.setdefault(ring_id, [])
        lst.insert(len(lst) if position is None else max(0, min(int(position), len(lst))), agent)
    c["rings"] = rl
    c["orbit"] = {k: v for k, v in o.items() if v}
    save_config(c)
    return c["orbit"]


def ring_index(name: str, i: int, n: int, ring_list: List[dict], orbit: Dict[str, List[str]]) -> int:
    """Which ring an agent is on. Unplaced agents are spread from the inside out (same as before for 3 rings)."""
    for k, r in enumerate(ring_list):
        if name in (orbit.get(r["id"]) or []):
            return k
    R = len(ring_list)
    if R == 3:
        return min(i, 2) if n <= 3 else (0 if i < 2 else 1 if i < 5 else 2)
    return min(R - 1, (i * R) // max(1, n))
