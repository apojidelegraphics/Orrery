"""Recent log lines from Hermes and Orrery, with anything that looks like a secret blanked out."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

from .paths import hermes_home, orrery_home

SECRET = [
    re.compile(r"[MN][A-Za-z\d_-]{23,27}\.[A-Za-z\d_-]{6}\.[A-Za-z\d_-]{27,40}"),        # Discord bot token
    re.compile(r"\b\d{8,10}:[A-Za-z\d_-]{35}\b"),                                         # Telegram bot token
    re.compile(r"\b(?:sk|pk|rk|xox[abpr]|ghp|gho|github_pat|hf)[-_][A-Za-z\d_-]{16,}"),  # API keys
    re.compile(r"(?i)(bearer\s+|token[\"'=:\s]+|password[\"'=:\s]+|api[_-]?key[\"'=:\s]+)[^\s\"',]{8,}"),
    re.compile(r"eyJ[A-Za-z\d_-]{10,}\.[A-Za-z\d_-]{10,}\.[A-Za-z\d_-]{10,}"),           # JWTs
]


def redact(line: str) -> str:
    for rx in SECRET:
        line = rx.sub(lambda m: (m.group(1) if m.groups() else "") + "•••", line)
    return line


def sources() -> Dict[str, Path]:
    logs = hermes_home() / "logs"
    out = {"gateway": logs / "gateway.log", "agent": logs / "agent.log", "errors": logs / "errors.log",
           "orrery": orrery_home() / "daemon.log"}
    return {k: v for k, v in out.items() if v.exists()}


def tail(path: Path, lines: int = 300, max_bytes: int = 2_000_000) -> List[str]:
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - max_bytes))
        data = f.read().decode("utf-8", errors="replace")
    out = data.splitlines()
    if size > max_bytes:
        out = out[1:]
    return out[-lines:]


def read(source: str = "gateway", agent: Optional[str] = None, level: Optional[str] = None,
         query: Optional[str] = None, lines: int = 300) -> dict:
    src = sources()
    if source not in src:
        return {"sources": list(src), "source": source, "lines": []}
    raw = tail(src[source], lines=4000 if (agent or level or query) else min(int(lines), 2000))
    out = []
    for ln in raw:
        if agent and agent.lower() not in ln.lower():
            continue
        if level and f" {level.upper()} " not in ln and f"[{level.upper()}]" not in ln:
            continue
        if query and query.lower() not in ln.lower():
            continue
        out.append(redact(ln))
    return {"sources": list(src), "source": source, "lines": out[-int(lines):]}
