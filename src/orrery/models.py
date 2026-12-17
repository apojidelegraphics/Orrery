"""Switch an agent's model. Hermes keeps it in the profile's config.yaml (model.default and model.provider);
Orrery changes it with `hermes config set`, after saving a copy of config.yaml."""
from __future__ import annotations

import re
import shutil
import time
from typing import Optional

from .agents import discover, find
from .info import hermes_cmd
from .util import read_json

_OK = re.compile(r"^[A-Za-z0-9._:/@+-]{1,120}$")


def _current(home) -> dict:
    try:
        text = (home / "config.yaml").read_text(encoding="utf-8")
    except OSError:
        return {"model": None, "provider": None}
    blk = re.search(r"^model:\s*\n((?:[ \t]+.*\n?)+)", text, re.M)
    if blk:
        g = lambda k: (re.search(rf"^[ \t]+{k}:\s*['\"]?([^'\"\n#]+)", blk.group(1), re.M) or [None, None])[1]  # noqa: E731
        return {"model": (g("default") or g("name") or g("model") or "").strip() or None, "provider": (g("provider") or "").strip() or None}
    m = re.search(r"^model:\s*['\"]?([^'\"\n#{]+)", text, re.M)
    return {"model": m.group(1).strip() if m else None, "provider": None}


def catalog(name: Optional[str] = None) -> dict:
    """Current model for each agent (or one), and the models Hermes has seen per provider."""
    agents = [find(name)] if name else discover()
    if name and not agents[0]:
        raise ValueError("no such agent")
    providers: dict = {}
    for a in discover():
        cache = read_json(a.home / "provider_models_cache.json", default={}) or {}
        for prov, v in cache.items():
            if isinstance(v, dict) and isinstance(v.get("models"), list):
                s = providers.setdefault(prov, set())
                s.update(str(m) for m in v["models"][:400])
    cur = {a.name: _current(a.home) for a in agents}
    for c in cur.values():                       # always offer what's in use now
        if c["provider"] and c["model"]:
            providers.setdefault(c["provider"], set()).add(c["model"])
    return {"agents": cur, "providers": {k: sorted(v) for k, v in sorted(providers.items())}}


def set_model(name: str, model: str, provider: Optional[str] = None) -> dict:
    a = find(name)
    if not a:
        raise ValueError("no such agent")
    model, provider = (model or "").strip(), (provider or "").strip() or None
    if not _OK.match(model) or (provider and not _OK.match(provider)):
        raise ValueError("That doesn't look like a model name")
    cfg = a.home / "config.yaml"
    if cfg.exists():
        shutil.copy2(cfg, cfg.with_name(f"config.yaml.bak-{time.strftime('%Y%m%d-%H%M%S')}"))
    before = _current(a.home)
    ok, msg = hermes_cmd(a, "config", "set", "model.default", model, timeout=60)
    if ok and provider and provider != before.get("provider"):
        ok, msg = hermes_cmd(a, "config", "set", "model.provider", provider, timeout=60)
    if not ok:
        raise ValueError(f"Hermes didn't change it: {msg}")
    return {"agent": a.name, "before": before, "now": _current(a.home),
            "note": "New conversations use it. Restart the gateway to switch the ones already running."}
