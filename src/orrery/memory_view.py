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
