"""Snapshots: save every agent's setup before a big change, and put it back with one click.

A snapshot is a zip in ~/.hermes/orrery/snapshots/ with, for each profile: config.yaml, SOUL.md, cron/jobs.json,
memories/*.md and the skills folder's SKILL.md files, plus Orrery's own settings. Never .env files, tokens,
auth files, sessions, logs or databases. Restoring first takes a snapshot of how things are now."""
from __future__ import annotations

import io
import json
import re
import time
import zipfile
from pathlib import Path
from typing import List, Optional

from .agents import discover
from .paths import hermes_home, orrery_home

KEEP = 30
SECRET = re.compile(r"(\.env|auth|token|secret|credential|\.key|\.pem)", re.I)
PER_PROFILE = ["config.yaml", "SOUL.md", "cron/jobs.json"]
ORRERY = ["config.json", "statuses.json"]


def _dir() -> Path:
    d = orrery_home() / "snapshots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _files() -> List[tuple]:
    """(path in zip, real path)"""
    out = []
    for a in discover():
        base = "default" if getattr(a, "is_default", False) else f"profiles/{a.name}"
        for rel in PER_PROFILE:
            p = a.home / rel
            if p.is_file():
                out.append((f"{base}/{rel}", p))
        for p in sorted((a.home / "memories").glob("*.md")):
            out.append((f"{base}/memories/{p.name}", p))
        sk = a.home / "skills"
        if sk.is_dir():
            for p in sorted(sk.rglob("SKILL.md")):
                out.append((f"{base}/skills/{p.relative_to(sk)}", p))
    for rel in ORRERY:
        p = orrery_home() / rel
        if p.is_file():
            out.append((f"orrery/{rel}", p))
    return [(z, p) for z, p in out if not SECRET.search(p.name) and p.stat().st_size < 2_000_000]


def take(note: str = "", auto: bool = False) -> dict:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}{'-auto' if auto else ''}.zip"
    files = _files()
    with zipfile.ZipFile(_dir() / name, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("snapshot.json", json.dumps({"at": time.time(), "note": note[:200], "auto": auto,
                                                "agents": sorted({f.split('/')[1] for f, _ in files if f.startswith('profiles/')} | ({"default"} if any(f.startswith("default/") for f, _ in files) else set())),
                                                "files": len(files)}))
        for zp, p in files:
            z.write(p, zp)
    snaps = sorted(_dir().glob("*.zip"))
    for old in snaps[:-KEEP]:
        old.unlink(missing_ok=True)
    return info(name)


def info(name: str) -> dict:
    p = _dir() / name
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}(-auto)?\.zip", name) or not p.is_file():
        raise ValueError("no such snapshot")
    with zipfile.ZipFile(p) as z:
        meta = json.loads(z.read("snapshot.json"))
        names = [n for n in z.namelist() if n != "snapshot.json"]
    return {"name": name, "at": meta.get("at"), "note": meta.get("note", ""), "auto": meta.get("auto", False),
            "agents": meta.get("agents", []), "files": len(names), "bytes": p.stat().st_size}


def list_all() -> List[dict]:
    out = []
    for p in sorted(_dir().glob("*.zip"), reverse=True):
        try:
            out.append(info(p.name))
        except Exception:  # noqa: BLE001
            continue
    return out


def _real(zpath: str) -> Optional[Path]:
    parts = zpath.split("/")
    if ".." in parts or SECRET.search(parts[-1]):
        return None
    if parts[0] == "orrery" and len(parts) == 2 and parts[1] in ORRERY:
        return orrery_home() / parts[1]
    if parts[0] == "default" and len(parts) >= 2:
        return hermes_home().joinpath(*parts[1:])
    if parts[0] == "profiles" and len(parts) >= 3 and re.fullmatch(r"[a-z0-9_-]{1,40}", parts[1]):
        home = hermes_home() / "profiles" / parts[1]
        if not home.is_dir():
            return None
        return home.joinpath(*parts[2:])
    return None


def changes(name: str) -> List[dict]:
    """What restoring would change: [{file, state: changed|missing-now|same}]"""
    out = []
    with zipfile.ZipFile(_dir() / info(name)["name"]) as z:
        for n in z.namelist():
            if n == "snapshot.json":
                continue
            real = _real(n)
            if real is None:
                continue
            cur = real.read_bytes() if real.is_file() else None
            old = z.read(n)
            out.append({"file": n, "state": "same" if cur == old else ("missing now" if cur is None else "changed")})
    return [x for x in out if x["state"] != "same"]


def restore(name: str, only: Optional[List[str]] = None) -> dict:
    """Put files back (all, or only the ones listed). Takes a snapshot of now first."""
    meta = info(name)
    before = take(note=f"before restoring {meta['name']}", auto=True)
    done = []
    with zipfile.ZipFile(_dir() / meta["name"]) as z:
        for n in z.namelist():
            if n == "snapshot.json" or (only and n not in only):
                continue
            real = _real(n)
            if real is None:
                continue
            data = z.read(n)
            if real.is_file() and real.read_bytes() == data:
                continue
            real.parent.mkdir(parents=True, exist_ok=True)
            tmp = real.with_name("." + real.name + ".orrery-restore")
            tmp.write_bytes(data)
            tmp.replace(real)
            done.append(n)
    return {"restored": done, "backup": before["name"],
            "note": "Restart the gateway so the agents load it." if any("/config.yaml" in d or "/SOUL.md" in d or "jobs.json" in d for d in done) else ""}


def delete(name: str) -> None:
    (_dir() / info(name)["name"]).unlink()


def daily() -> Optional[dict]:
    """One automatic snapshot a day (called from the status service)."""
    today = time.strftime("%Y%m%d")
    if any(p.name.startswith(today) and p.name.endswith("-auto.zip") for p in _dir().glob("*.zip")):
        return None
    return take(note="daily", auto=True)
