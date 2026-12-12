"""Where things live. Nothing here is specific to one person's setup."""
from __future__ import annotations

import os
from pathlib import Path


def hermes_home() -> Path:
    """The Hermes home folder (HERMES_ROOT/HERMES_HOME env, else ~/.hermes)."""
    for var in ("ORRERY_HERMES_HOME", "HERMES_ROOT"):
        v = os.environ.get(var)
        if v:
            return Path(v).expanduser()
    v = os.environ.get("HERMES_HOME")
    if v:
        p = Path(v).expanduser()
        # A profile's HERMES_HOME is <root>/profiles/<name>; climb back to the root.
        if p.parent.name == "profiles":
            return p.parent.parent
        return p
    return Path.home() / ".hermes"


def orrery_home() -> Path:
    """Orrery's own data folder, kept inside the Hermes home so backups pick it up."""
    v = os.environ.get("ORRERY_HOME")
    p = Path(v).expanduser() if v else hermes_home() / "orrery"
    p.mkdir(parents=True, exist_ok=True)
    return p


def state_dir() -> Path:
    p = orrery_home() / "state"
    p.mkdir(parents=True, exist_ok=True)
    return p
