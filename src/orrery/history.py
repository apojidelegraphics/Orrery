"""Run history for one routine: every run Hermes recorded, with how long it took, how it ended,
whether it was delivered, what it cost, and what it said."""
from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .agents import find
from .sqlsnap import snapshot

_JOB = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
_RUN = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}$")


def _when(v) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(v)).astimezone().replace(tzinfo=None) if v else None
    except ValueError:
        return None


def _outputs(home: Path, job_id: str) -> List[Path]:
    d = home / "cron" / "output" / job_id
    return sorted(d.glob("*.md"), reverse=True) if d.is_dir() else []


def _response(text: str) -> str:
    m = re.search(r"^##\s*Response\s*$", text, re.M)
    body = text[m.end():] if m else text
    return body.strip()


def runs(agent: str, job_id: str, limit: int = 20) -> dict:
    a = find(agent)
    if not a:
        raise ValueError("no such agent")
    if not _JOB.match(job_id or ""):
        raise ValueError("bad routine id")
    rows: List[dict] = []
    with snapshot(a.home / "cron" / "executions.db") as con:
        if con is not None:
            try:
                cur = con.execute("SELECT started_at, finished_at, status, error, delivery_outcome, scheduled_instant FROM executions "
                                  "WHERE job_id = ? ORDER BY COALESCE(started_at, claimed_at) DESC LIMIT ?", (job_id, limit))
                for s, f, st, err, dlv, sch in cur.fetchall():
                    st0, fi = _when(s), _when(f)
                    rows.append({"started": st0.isoformat() if st0 else None, "finished": fi.isoformat() if fi else None,
                                 "seconds": round((fi - st0).total_seconds()) if st0 and fi else None,
                                 "status": st, "error": (err or "")[:300] or None, "delivered": dlv})
            except Exception:  # noqa: BLE001  (older Hermes: no executions table)
                rows = []
    # tokens and cost from the sessions Hermes keeps for each run (cron_<job>_<YYYYmmdd_HHMMSS>)
    cost, timed = {}, []
    with snapshot(a.home / "state.db") as con:
        if con is not None:
            try:
                cols = {r[1] for r in con.execute("PRAGMA table_info(sessions)")}
                c = "COALESCE(actual_cost_usd, estimated_cost_usd)" if "actual_cost_usd" in cols else ("estimated_cost_usd" if "estimated_cost_usd" in cols else "0")
                for sid, ti, to, cc in con.execute(f"SELECT id, input_tokens, output_tokens, {c} FROM sessions WHERE id LIKE ?", (f"cron_{job_id}_%",)):
                    m = re.search(r"_(\d{8}_\d{6})$", sid)
                    if m:
                        cost[m.group(1)] = (int(ti or 0) + int(to or 0), float(cc or 0))
                if "source" in cols and "started_at" in cols:      # newer Hermes: source='cron', matched by start time
                    timed = [(float(t or 0), int(ti or 0) + int(to or 0), float(cc or 0)) for t, ti, to, cc in con.execute(
                        f"SELECT started_at, input_tokens, output_tokens, {c} FROM sessions WHERE source = 'cron' AND started_at > ?",
                        (time.time() - 60 * 86400,))]
            except Exception:  # noqa: BLE001
                pass
    for r in rows:
        r["tokens"] = r["cost"] = None
        st0, fi = _when(r["started"]), _when(r["finished"])
        if st0 and timed:
            lo, hi = st0.timestamp() - 90, (fi or st0).timestamp() + 30
            hit = next((x for x in timed if lo <= x[0] <= hi), None)
            if hit:
                r["tokens"], r["cost"] = hit[1], round(hit[2], 4)
    outs = _outputs(a.home, job_id)
    out_by_min = {p.stem[:16]: p for p in outs}                       # "2026-12-16_07-01"
    for r in rows:
        r["output"] = None
        for key in (r["started"], r["finished"]) if r["tokens"] is None else ():
            if key:
                k = key[:19].replace("-", "").replace(":", "").replace("T", "_")      # 20261216_070029
                hit = cost.get(k) or next((v for kk, v in cost.items() if kk[:12] == k[:12]), None)
                if hit:
                    r["tokens"], r["cost"] = hit[0], round(hit[1], 4)
                    break
        if r["finished"]:
            p = out_by_min.get(r["finished"][:16].replace("T", "_").replace(":", "-"))
            if p:
                r["output"] = p.stem
                try:
                    r["preview"] = _response(p.read_text(encoding="utf-8", errors="replace"))[:240]
                except OSError:
                    pass
    if not rows:                                                       # no executions table: the output files alone
        for p in outs[:limit]:
            if _RUN.match(p.stem):
                rows.append({"started": None, "finished": datetime.strptime(p.stem, "%Y-%m-%d_%H-%M-%S").isoformat(),
                             "seconds": None, "status": "completed", "error": None, "delivered": None,
                             "tokens": None, "cost": None, "output": p.stem,
                             "preview": _response(p.read_text(encoding="utf-8", errors="replace"))[:240]})
    try:
        from .chains import started_by
        marks = started_by(a.name, job_id)
    except Exception:  # noqa: BLE001
        marks = []
    for r in rows:
        st0 = _when(r["started"])
        r["chained"] = bool(st0 and any(0 <= st0.timestamp() - m <= 600 for m in marks))
    done = [r for r in rows if r["status"] == "completed"]
    secs = [r["seconds"] for r in rows if r["seconds"]]
    return {"agent": a.name, "id": job_id, "runs": rows,
            "summary": {"runs": len(rows), "ok": len(done), "failed": sum(1 for r in rows if r["status"] in ("failed", "missed", "unknown")),
                        "avg_seconds": round(sum(secs) / len(secs)) if secs else None,
                        "cost": round(sum(r["cost"] or 0 for r in rows), 4)}}


def output(agent: str, job_id: str, run: str) -> dict:
    a = find(agent)
    if not a or not _JOB.match(job_id or "") or not _RUN.match(run or ""):
        raise ValueError("no such run")
    p = a.home / "cron" / "output" / job_id / f"{run}.md"
    if not p.is_file():
        raise ValueError("no such run")
    return {"run": run, "text": _response(p.read_text(encoding="utf-8", errors="replace"))[:40000]}


def cron_windows(agent, since: float) -> list:
    """[(job_id, start, end)] for every run Hermes recorded since `since` (epoch seconds), newest last.
    Newer Hermes names routine sessions local-…, so costs match a session to the run it falls inside."""
    out = []
    with snapshot(agent.home / "cron" / "executions.db") as con:
        if con is None:
            return out
        try:
            for jid, s, f in con.execute("SELECT job_id, started_at, finished_at FROM executions WHERE started_at IS NOT NULL"):
                st, fi = _when(s), _when(f)
                if st and st.timestamp() >= since - 3600:
                    out.append((jid, st.timestamp(), (fi or st).timestamp()))
        except Exception:  # noqa: BLE001
            return []
    return sorted(out, key=lambda x: x[1])


def job_at(windows: list, t: float):
    for jid, st, fi in windows:
        if st - 90 <= t <= fi + 30:
            return jid
    return None
