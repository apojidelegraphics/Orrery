"""Make, change and remove routines (Hermes cron jobs) through Hermes' own `hermes cron` commands."""
from __future__ import annotations

import re
from typing import Optional

from .agents import find
from .info import hermes_cmd

ID_RX = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
PRESETS = [("every 30m", "Every 30 minutes"), ("every 1h", "Every hour"), ("0 9 * * *", "Every day at 9:00"),
           ("0 8 * * 1-5", "Weekdays at 8:00"), ("0 21 * * *", "Every evening at 21:00"), ("0 10 * * 1", "Mondays at 10:00")]


def _agent(name: str):
    a = find(str(name or ""))
    if not a:
        raise ValueError("no such agent")
    return a


def get(agent: str, job_id: str) -> dict:
    a = _agent(agent)
    for j in a.cron_jobs():
        if isinstance(j, dict) and str(j.get("id")) == job_id:
            sch = j.get("schedule_display") or (j.get("schedule") or {}).get("display") or (j.get("schedule") or {}).get("expr") or ""
            return {"agent": a.name, "id": job_id, "name": j.get("name") or "", "schedule": str(sch),
                    "prompt": j.get("prompt") or "", "deliver": str(j.get("deliver") or ""),
                    "enabled": bool(j.get("enabled", True)) and j.get("state") != "paused",
                    "script": j.get("script") or "", "skills": j.get("skills") or ([j["skill"]] if j.get("skill") else [])}
    raise ValueError("no such routine")


def _check(schedule: str, prompt: str, name: str, deliver: str):
    if not schedule.strip():
        raise ValueError("Pick when it runs")
    if len(prompt) > 20000:
        raise ValueError("The instructions are too long")
    if deliver and not re.fullmatch(r"[A-Za-z0-9_:@.\-]{1,120}", deliver):
        raise ValueError("That delivery target doesn't look right")
    if len(name) > 80:
        raise ValueError("The name is too long")


def create(agent: str, schedule: str, prompt: str, name: str = "", deliver: str = "") -> tuple:
    a = _agent(agent)
    schedule, prompt, name, deliver = schedule.strip(), prompt.strip(), name.strip(), deliver.strip()
    _check(schedule, prompt, name, deliver)
    if not prompt:
        raise ValueError("Write what the routine should do")
    args = ["cron", "create", schedule, prompt]
    if name:
        args += ["--name", name]
    if deliver:
        args += ["--deliver", deliver]
    return hermes_cmd(a, *args, timeout=90)


def edit(agent: str, job_id: str, schedule: Optional[str] = None, prompt: Optional[str] = None,
         name: Optional[str] = None, deliver: Optional[str] = None) -> tuple:
    a = _agent(agent)
    if not ID_RX.match(job_id or ""):
        raise ValueError("bad routine id")
    cur = get(a.name, job_id)
    _check(schedule if schedule is not None else cur["schedule"], prompt or "", name or "", deliver or "")
    args = ["cron", "edit", job_id]
    for flag, new, old in (("--schedule", schedule, cur["schedule"]), ("--prompt", prompt, cur["prompt"]),
                           ("--name", name, cur["name"]), ("--deliver", deliver, cur["deliver"])):
        if new is not None and new.strip() != str(old).strip():
            args += [flag, new.strip()]
    if len(args) == 3:
        return True, "Nothing changed"
    return hermes_cmd(a, *args, timeout=90)


def remove(agent: str, job_id: str) -> tuple:
    a = _agent(agent)
    if not ID_RX.match(job_id or ""):
        raise ValueError("bad routine id")
    return hermes_cmd(a, "cron", "remove", job_id, timeout=60)
