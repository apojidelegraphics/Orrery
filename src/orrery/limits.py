"""Plan limits from your model provider (e.g. Nous Portal: today / this week / this month),
read with Hermes' own `hermes usage --json`. Orrery never sees or stores your login."""
from __future__ import annotations

import json
import re
import subprocess
import time
from typing import Optional

_CACHE = {"at": 0.0, "value": None}
CACHE_SECONDS = 300


def _run(exe: str, provider: Optional[str]) -> Optional[dict]:
    args = [exe, "usage", "--json"] + (["--provider", provider] if provider else [])
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=30)
    except Exception:
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return {"error": (r.stderr or "").strip().splitlines()[-1][:200] if r.stderr.strip() else "no usage available"}
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"error": "couldn't read hermes usage output"}


def _detail(line: str) -> dict:
    """'Top-up credits: $10.00' -> {'label': 'Top-up credits', 'value': '$10.00'}"""
    m = re.match(r"\s*([^:]{2,40}):\s*(.+)$", line)
    return {"label": m.group(1).strip(), "value": m.group(2).strip()} if m else {"label": line.strip(), "value": ""}


def plan_limits(refresh: bool = False) -> dict:
    if not refresh and _CACHE["value"] is not None and time.time() - _CACHE["at"] < CACHE_SECONDS:
        return _CACHE["value"]
    from .util import find_exe
    exe = find_exe("hermes")
    if not exe:
        out = {"ok": False, "error": "hermes command not found"}
    else:
        doc = None
        for provider in ("nous", None):          # Nous Portal first, then whatever provider is configured
            doc = _run(exe, provider)
            if doc and not doc.get("error") and (doc.get("windows") or doc.get("details")):
                break
        if not doc or doc.get("error"):
            out = {"ok": False, "error": (doc or {}).get("error") or "no usage available"}
        else:
            skip = re.compile(r"(?i)^(top up via|\(dev fixture)")
            out = {"ok": True, "provider": doc.get("provider"), "title": doc.get("title"), "plan": doc.get("plan"),
                   "fetched_at": doc.get("fetched_at"),
                   "windows": [{"label": w.get("label"), "used_percent": w.get("used_percent"),
                                "resets_at": w.get("resets_at"), "detail": w.get("detail")}
                               for w in doc.get("windows") or []],
                   "details": [_detail(d) for d in doc.get("details") or [] if d and not skip.match(d)],
                   "unavailable_reason": doc.get("unavailable_reason")}
    _CACHE.update(at=time.time(), value=out)
    return out
