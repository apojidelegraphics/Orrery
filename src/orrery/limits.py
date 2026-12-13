"""Plan limits from your model provider (e.g. Nous Portal: today / this week / this month).

Asked through Hermes' own code, in Hermes' own Python, with the sign-in Hermes already has:
first the Nous Portal account view (what `/usage` shows in a chat), then `hermes usage --json`
for other providers. Orrery never sees or stores your login."""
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


NOUS_SNIPPET = r"""
import json
out = {}
try:
    from agent.account_usage_nous import _fetch_portal_account, build_nous_credits_snapshot
    info, err = None, None
    for stored in (True, False):
        try:
            info = _fetch_portal_account(20, stored_token_only=stored)
            if info is not None and getattr(info, "logged_in", False):
                break
        except Exception as e:
            err = type(e).__name__
    snap = build_nous_credits_snapshot(info, cta=False) if info is not None else None
    if snap is not None:
        from hermes_cli.subcommands.usage import usage_snapshot_document
        out = usage_snapshot_document(snap)
        acc = getattr(info, "paid_service_access_info", None)
        cap = getattr(acc, "member_spend_cap_usd", None) if acc is not None else None
        if cap is not None:
            out["spend_cap"] = {"cap": cap, "spent": getattr(acc, "member_spend_usd", None),
                                "remaining": getattr(acc, "member_spend_cap_remaining_usd", None)}
    else:
        out = {"error": "not signed in to Nous Portal" if info is None or not getattr(info, "logged_in", False) else "no plan data", "why": err}
except Exception as e:
    out = {"error": "this Hermes version can't report plan limits", "why": type(e).__name__}
print(json.dumps(out, default=str))
"""


def hermes_python(exe: str) -> Optional[str]:
    """The Python Hermes runs on, from the `hermes` launcher's first line."""
    import os
    import shutil
    try:
        with open(exe, "rb") as f:
            first = f.readline(400).decode("utf-8", "replace").strip()
    except OSError:
        return None
    if not first.startswith("#!"):
        return None
    parts = first[2:].split()
    if not parts:
        return None
    if os.path.basename(parts[0]) == "env" and len(parts) > 1:
        py = shutil.which(parts[-1])
    else:
        py = parts[0] if os.path.exists(parts[0]) else None
    return py if py and "python" in os.path.basename(py).lower() else None


def _nous(exe: str) -> Optional[dict]:
    py = hermes_python(exe)
    if not py:
        return None
    try:
        r = subprocess.run([py, "-c", NOUS_SNIPPET], capture_output=True, text=True, timeout=40)
        line = (r.stdout or "").strip().splitlines()[-1] if r.stdout.strip() else ""
        return json.loads(line) if line else None
    except Exception:
        return None


def _detail(line: str) -> dict:
    """'Top-up credits: $10.00' -> {'label': 'Top-up credits', 'value': '$10.00'}"""
    m = re.match(r"\s*([^:]{2,40}):\s*(.+)$", line)
    return {"label": m.group(1).strip(), "value": m.group(2).strip()} if m else {"label": line.strip(), "value": ""}


def plan_limits(refresh: bool = False) -> dict:
    if not refresh and _CACHE["value"] is not None and time.time() - _CACHE["at"] < CACHE_SECONDS:
        return _CACHE["value"]
    from .paths import orrery_home
    from .util import find_exe, read_json
    beacon = read_json(orrery_home() / "state" / "_plan_limits.json", default=None)
    exe = find_exe("hermes")
    if isinstance(beacon, dict) and time.time() - float(beacon.get("_at", 0) or 0) < 20 * 60 and (beacon.get("windows") or beacon.get("details")):
        doc = beacon                              # reported from inside Hermes by the orrery-agent plugin
        out = None
    elif not exe:
        doc, out = None, {"ok": False, "error": "no report from Hermes yet (it refreshes every 5 minutes after `orrery setup --restart`)"}
    else:
        doc, out = _nous(exe), None                          # Nous Portal through Hermes' own code
    if out is None:
        if not doc or doc.get("error"):
            nous_err = (doc or {}).get("error")
            for provider in (None, "nous"):       # then whatever `hermes usage` supports
                d2 = _run(exe, provider)
                if d2 and not d2.get("error") and (d2.get("windows") or d2.get("details")):
                    doc = d2
                    break
            else:
                doc = {"error": nous_err or (d2 or {}).get("error") or "no usage available"}
        if not doc or doc.get("error"):
            out = {"ok": False, "error": ((doc or {}).get("error") or "no usage available")
                   + ". Hermes reports plan limits to Orrery from the inside every 5 minutes once the updated agent plugin is loaded (orrery setup --restart)"}
        else:
            skip = re.compile(r"(?i)^(top up via|\(dev fixture)")
            out = {"ok": True, "provider": doc.get("provider"), "title": doc.get("title"), "plan": doc.get("plan"),
                   "fetched_at": doc.get("fetched_at"),
                   "windows": [{"label": w.get("label"), "used_percent": w.get("used_percent"),
                                "resets_at": w.get("resets_at"), "detail": w.get("detail")}
                               for w in doc.get("windows") or []],
                   "details": [_detail(d) for d in doc.get("details") or [] if d and not skip.match(d)],
                   "unavailable_reason": doc.get("unavailable_reason")}
            sc = doc.get("spend_cap")
            if isinstance(sc, dict) and sc.get("cap") is not None:
                cap, spent = float(sc["cap"]), float(sc.get("spent") or 0)
                out["spend_cap"] = {"cap": cap, "spent": spent,
                                    "used_percent": max(0.0, min(100.0, spent / cap * 100)) if cap > 0 else 0.0}
    _CACHE.update(at=time.time(), value=out)
    return out
