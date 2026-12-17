"""Read a Hermes SQLite file without touching the live one.

Hermes refuses to serve a profile when another process still holds an old copy of its write-ahead
log ("session store is unusable"). So for anything that isn't a quick read, Orrery copies the
database (and its -wal) to a temporary folder and reads the copy. The live files are never opened.
"""
from __future__ import annotations

import contextlib
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Iterator, Optional


@contextlib.contextmanager
def snapshot(path: Path) -> Iterator[Optional[sqlite3.Connection]]:
    path = Path(path)
    if not path.exists():
        yield None
        return
    tmp = Path(tempfile.mkdtemp(prefix="orrery-db-"))
    con = None
    try:
        dst = tmp / path.name
        shutil.copy2(path, dst)
        wal = path.with_name(path.name + "-wal")
        if wal.exists():
            try:
                shutil.copy2(wal, tmp / wal.name)
            except OSError:
                pass
        con = sqlite3.connect(str(dst), timeout=2)
    except (OSError, sqlite3.Error):
        con = None
    try:
        yield con
    finally:
        if con is not None:
            con.close()
        shutil.rmtree(tmp, ignore_errors=True)
