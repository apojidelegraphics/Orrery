"""Read-only view of what your agents remember: each agent's own memory files (MEMORY.md, USER.md)
and the team's shared Holographic memory (facts in ~/.hermes/shared/memory_store.db).

Nothing here writes. The shared database is read from a copy, so Hermes is never disturbed."""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from .agents import discover, find
from .paths import hermes_home
from .sqlsnap import snapshot

FILES = ("MEMORY.md", "USER.md")
MAX = 60_000


def _memory_db() -> Optional[Path]:
    """The shared store a profile points at (plugins.hermes-memory-store.db_path), else the usual place."""
    for a in discover():
        try:
            text = (a.home / "config.yaml").read_text(encoding="utf-8")
        except OSError:
            continue
        m = re.search(r"hermes-memory-store:\s*\n(?:[ \t]+.*\n)*?[ \t]+db_path:\s*['\"]?([^'\"\n#]+)", text)
        if m:
            p = Path(m.group(1).strip()).expanduser()
            if p.exists():
                return p
    p = hermes_home() / "shared" / "memory_store.db"
    return p if p.exists() else None


def agents() -> List[dict]:
    out = []
    for a in discover():
        files = []
        for n in FILES:
            p = a.home / "memories" / n
            if p.is_file():
                files.append({"name": n, "bytes": p.stat().st_size, "updated": p.stat().st_mtime})
        out.append({"name": a.name, "title": a.title, "files": files})
    return out


def agent_memory(name: str) -> dict:
    a = find(name)
    if not a:
        raise ValueError("no such agent")
    files = []
    for n in FILES:
        p = a.home / "memories" / n
        if p.is_file():
            try:
                text = p.read_text(encoding="utf-8", errors="replace")[:MAX]
            except OSError:
                continue
            entries = [e.strip() for e in re.split(r"\n\s*§\s*\n|\n{2,}", text) if e.strip()]
            files.append({"name": n, "text": text, "entries": entries, "updated": p.stat().st_mtime,
                          "what": "what it has learned" if n == "MEMORY.md" else "what it knows about you"})
    return {"name": a.name, "title": a.title, "files": files}


def facts(q: str = "", category: str = "", agent: str = "", limit: int = 200) -> dict:
    """Shared facts, newest first. q searches the text; agent narrows to facts that name that agent."""
    db = _memory_db()
    out = {"db": bool(db), "facts": [], "categories": [], "total": 0}
    if not db:
        return out
    with snapshot(db) as con:
        if con is None:
            return out
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(facts)")}
            when = next((c for c in ("updated_at", "created_at") if c in cols), None)
            sel = ["fact_id", "content", "category", "tags", "trust_score"] + ([when] if when else [])
            where, args = [], []
            if q:
                where.append("(content LIKE ? OR tags LIKE ?)")
                args += [f"%{q}%", f"%{q}%"]
            if category:
                where.append("category = ?")
                args.append(category)
            if agent:
                where.append("(content LIKE ? OR tags LIKE ?)")
                args += [f"%{agent}%", f"%{agent}%"]
            sql = f"SELECT {', '.join(sel)} FROM facts" + (" WHERE " + " AND ".join(where) if where else "") + \
                  " ORDER BY fact_id DESC LIMIT ?"
            try:
                forgotten = {r[0] for r in con.execute("SELECT fact_id FROM forgotten")}
            except Exception:  # noqa: BLE001
                forgotten = set()
            for r in con.execute(sql, args + [int(limit)]):
                if r[0] in forgotten:
                    continue
                out["facts"].append({"id": r[0], "text": r[1], "category": r[2] or "general", "tags": r[3] or "",
                                     "trust": round(float(r[4] or 0), 2), "at": r[5] if when else None})
            out["categories"] = [c for (c,) in con.execute("SELECT DISTINCT category FROM facts ORDER BY category") if c]
            out["total"] = con.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
        except Exception:  # noqa: BLE001
            pass
    return out


# ---------------------------------------------------------------- tools (0.11)
def _flags_path():
    from .paths import state_dir
    return state_dir() / "memory_flags.json"


def flags() -> dict:
    from .util import read_json
    return read_json(_flags_path(), default=None) or {}


def flag_fact(fact_id: int, kind: str, note: str = "", to: str = "plutarch") -> dict:
    """Mark a shared fact wrong or outdated. Orrery never edits Hermes' memory itself: it hands the fix to your
    memory agent (Plutarch by default) as a handoff card, the way your agents pass work to each other."""
    import time as _t
    from .info import handoffs_dir
    from .util import write_json
    if kind not in ("wrong", "outdated", "duplicate", "ok"):
        raise ValueError("kind must be wrong, outdated, duplicate or ok")
    f = next((x for x in facts(limit=5000)["facts"] if x["id"] == int(fact_id)), None)
    if not f:
        raise ValueError("no such fact")
    fl = flags()
    if kind == "ok":
        fl.pop(str(fact_id), None)
        write_json(_flags_path(), fl)
        return {"id": fact_id, "flag": None}
    card = None
    d = handoffs_dir()
    agent = find(to)
    if d and agent:
        d.mkdir(parents=True, exist_ok=True)
        name = f"H-{_t.strftime('%Y%m%d-%H%M%S')}-lucas-to-{agent.name}.md"
        what = {"wrong": "is wrong", "outdated": "is out of date", "duplicate": "repeats another fact"}[kind]
        body = (f"---\ntype: handoff\nfrom: lucas\nto: {agent.name}\nstatus: open\nrequested_by: lucas\ncreated: {_t.strftime('%Y-%m-%d %H:%M')}\n"
                f"source: orrery-memory\n---\n## Task\nShared memory fact #{fact_id} {what}. Fix it in the Holographic memory "
                f"(correct it, mark it ended, or merge it), then note what you changed below.\n\n**The fact:** {f['text'][:1500]}\n"
                + (f"\n**Lucas says:** {note.strip()[:1500]}\n" if note and note.strip() else "") + "\n## Result\n(to be filled in by the receiving agent)\n")
        (d / name).write_text(body, encoding="utf-8")
        card = name[:-3]
    fl[str(fact_id)] = {"kind": kind, "note": note[:500], "at": _t.time(), "card": card, "to": agent.name if agent else None}
    write_json(_flags_path(), fl)
    return {"id": fact_id, "flag": fl[str(fact_id)]}


_STOP = set("the a an and or of to in on for is was are be it its this that with at by from as not no but has have had will "
            "lucas his he him so if then than into about after before".split())


def conflicts(limit: int = 12) -> List[dict]:
    """Pairs of facts about the same thing that may disagree: lots of shared words, different numbers or dates."""
    F = facts(limit=2000)["facts"]
    toks = []
    for f in F:
        words = {w for w in re.findall(r"[a-z][a-z0-9'.-]{2,}", f["text"].lower()) if w not in _STOP}
        nums = set(re.findall(r"\b\d[\d.:/-]*\b", f["text"]))
        toks.append((f, words, nums))
    out = []
    for i in range(len(toks)):
        fa, wa, na = toks[i]
        for j in range(i + 1, len(toks)):
            fb, wb, nb = toks[j]
            if not wa or not wb:
                continue
            sim = len(wa & wb) / max(1, min(len(wa), len(wb)))
            if sim >= 0.55 and na and nb and na != nb:
                out.append({"a": fa, "b": fb, "similar": round(sim, 2), "differs": sorted((na ^ nb))[:6]})
    out.sort(key=lambda x: -x["similar"])
    return out[:limit]
