"""Statuses: an editable default rotation per agent, plus a timed custom status.

Priority when deciding what an agent shows:
  1. a live task the agent is working on right now (written by the orrery-agent plugin)
  2. a custom status you set, until it expires
  3. the default rotation, which changes every `rotate_minutes`
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .paths import hermes_home, orrery_home, state_dir
from .util import read_json, write_json

TASK_TTL = 15 * 60          # a task nobody refreshed for 15 min is treated as finished
DEFAULT_ROTATE = 20
MAX_LEN = 128               # Discord custom status limit


def _cfg_path() -> Path:
    return orrery_home() / "statuses.json"


def load() -> dict:
    data = read_json(_cfg_path(), default=None) or {}
    data.setdefault("version", 1)
    data.setdefault("rotate_minutes", DEFAULT_ROTATE)
    data.setdefault("agents", {})
    return data


def save(data: dict) -> None:
    write_json(_cfg_path(), data)


def _agent(data: dict, name: str) -> dict:
    a = data["agents"].setdefault(name.lower(), {})
    a.setdefault("defaults", [])
    a.setdefault("custom", None)
    return a


def _clean(text: str) -> str:
    text = " ".join(str(text).split())
    if not text:
        raise ValueError("status text is empty")
    return text[:MAX_LEN]


# ---------- custom status ----------
def set_custom(name: str, text: str, until: Optional[datetime]) -> dict:
    data = load()
    a = _agent(data, name)
    a["custom"] = {"text": _clean(text), "until": until.isoformat(timespec="seconds") if until else None,
                   "set_at": datetime.now().isoformat(timespec="seconds")}
    save(data)
    return a["custom"]


def clear_custom(name: str) -> None:
    data = load()
    _agent(data, name)["custom"] = None
    save(data)


# ---------- defaults ----------
def defaults(name: str) -> List[str]:
    return list(_agent(load(), name)["defaults"])


def add_default(name: str, text: str, at: Optional[int] = None) -> List[str]:
    data = load()
    d = _agent(data, name)["defaults"]
    t = _clean(text)
    if at is None or at >= len(d):
        d.append(t)
    else:
        d.insert(max(0, at), t)
    save(data)
    return list(d)


def remove_default(name: str, index: int) -> List[str]:
    data = load()
    d = _agent(data, name)["defaults"]
    if not 0 <= index < len(d):
        raise IndexError(f"no default #{index + 1}")
    d.pop(index)
    save(data)
    return list(d)


def edit_default(name: str, index: int, text: str) -> List[str]:
    data = load()
    d = _agent(data, name)["defaults"]
    if not 0 <= index < len(d):
        raise IndexError(f"no default #{index + 1}")
    d[index] = _clean(text)
    save(data)
    return list(d)


def move_default(name: str, index: int, to: int) -> List[str]:
    data = load()
    d = _agent(data, name)["defaults"]
    if not 0 <= index < len(d):
        raise IndexError(f"no default #{index + 1}")
    item = d.pop(index)
    d.insert(max(0, min(to, len(d))), item)
    save(data)
    return list(d)


def set_rotate(minutes: int, name: Optional[str] = None) -> None:
    if minutes < 1:
        raise ValueError("rotate must be at least 1 minute")
    data = load()
    if name:
        _agent(data, name)["rotate_minutes"] = minutes
    else:
        data["rotate_minutes"] = minutes
    save(data)


# ---------- live task (written by the plugin, read here) ----------
def task_path(name: str) -> Path:
    return state_dir() / f"{name.lower()}.json"


def set_task(name: str, text: Optional[str], source: str = "agent") -> None:
    if text:
        write_json(task_path(name), {"task": _clean(text), "at": time.time(), "source": source})
    else:
        write_json(task_path(name), {"task": None, "at": time.time(), "source": source})


def get_task(name: str, now: Optional[float] = None) -> Optional[str]:
    st = read_json(task_path(name), default={}) or {}
    now = now or time.time()
    if st.get("task") and now - float(st.get("at", 0)) < TASK_TTL:
        return st["task"]
    return None


# ---------- resolve ----------
@dataclass
class Status:
    kind: str                       # task | custom | default | none
    text: str
    until: Optional[datetime] = None
    next_default: Optional[str] = None
    rotate_minutes: int = DEFAULT_ROTATE


def resolve(name: str, now: Optional[datetime] = None, data: Optional[dict] = None) -> Status:
    now = now or datetime.now()
    data = data or load()
    a = data["agents"].get(name.lower(), {}) or {}
    rot = int(a.get("rotate_minutes") or data.get("rotate_minutes") or DEFAULT_ROTATE)
    defs = [d for d in a.get("defaults", []) if d]
    nxt = None
    cur_def = None
    if defs:
        slot = int(now.timestamp() // (rot * 60))
        cur_def = defs[slot % len(defs)]
        nxt = defs[(slot + 1) % len(defs)]
    task = get_task(name, now.timestamp())
    custom = a.get("custom")
    until = None
    if custom:
        until = datetime.fromisoformat(custom["until"]) if custom.get("until") else None
        if until and until <= now:
            custom = None   # expired: fall back to defaults (cleaned up lazily)
    if task:
        return Status("task", task, None, nxt, rot)
    if custom:
        return Status("custom", custom["text"], until, cur_def, rot)
    if cur_def:
        return Status("default", cur_def, None, nxt, rot)
    return Status("none", "", None, None, rot)


# ---------- presence (the green dot vs. the moon) ----------
PRESENCES = ("online", "idle", "dnd", "invisible")
DEFAULT_PRESENCE = {"working": "online", "idle": "idle", "idle_after": 25}


def presence_settings(data: Optional[dict] = None) -> dict:
    data = data or load()
    p = dict(DEFAULT_PRESENCE)
    p.update({k: v for k, v in (data.get("presence") or {}).items() if k in DEFAULT_PRESENCE})
    return p


def set_presence_settings(working: Optional[str] = None, idle: Optional[str] = None, idle_after: Optional[int] = None) -> dict:
    data = load()
    p = presence_settings(data)
    for k, v in (("working", working), ("idle", idle)):
        if v is not None:
            if v not in PRESENCES:
                raise ValueError(f"presence must be one of {', '.join(PRESENCES)}")
            p[k] = v
    if idle_after is not None:
        if not 0 <= int(idle_after) <= 1440:
            raise ValueError("idle_after must be 0-1440 minutes")
        p["idle_after"] = int(idle_after)
    data["presence"] = p
    save(data)
    return p


def last_activity(name: str) -> float:
    st = read_json(task_path(name), default={}) or {}
    return float(st.get("at", 0) or 0)


def presence(name: str, st: Optional["Status"] = None, now: Optional[float] = None, data: Optional[dict] = None) -> str:
    """online while the agent works and for `idle_after` minutes after; then idle (Discord's moon)."""
    now = now or time.time()
    p = presence_settings(data)
    st = st or resolve(name, data=data)
    if st.kind == "task" or now - last_activity(name) < p["idle_after"] * 60:
        return p["working"]
    return p["idle"]


def prune_expired(now: Optional[datetime] = None) -> int:
    """Remove expired custom statuses. Returns how many were cleared."""
    now = now or datetime.now()
    data = load()
    n = 0
    for a in data["agents"].values():
        c = a.get("custom")
        if c and c.get("until") and datetime.fromisoformat(c["until"]) <= now:
            a["custom"] = None
            n += 1
    if n:
        save(data)
    return n


# ---------- migration from the older live-status plugin ----------
def import_live_status(path: Optional[Path] = None, overwrite: bool = False) -> dict:
    """Copy rotating idle lines from ~/.hermes/shared/live-status.json into Orrery."""
    path = path or hermes_home() / "shared" / "live-status.json"
    src = read_json(path, default=None)
    if not isinstance(src, dict):
        raise FileNotFoundError(f"no live-status config at {path}")
    data = load()
    done = {}
    for name, lines in (src.get("idle") or {}).items():
        a = _agent(data, name)
        if a["defaults"] and not overwrite:
            continue
        a["defaults"] = [_clean(x) for x in lines if str(x).strip()]
        done[name] = len(a["defaults"])
    if src.get("rotate_minutes"):
        data["rotate_minutes"] = int(src["rotate_minutes"])
    if src.get("idle_after") and "presence" not in data:
        data["presence"] = dict(DEFAULT_PRESENCE, idle_after=int(src["idle_after"]))
    save(data)
    return done
