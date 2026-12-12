from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def write_json(path: Path, data: Any) -> None:
    """Atomic write: never leaves a half-written file if two processes race."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_env(path: Path) -> dict:
    """Parse a .env file. Values stay in memory only; callers must never print them."""
    out: dict = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            if k.startswith("export "):
                k = k[len("export "):].strip()
            v = v.strip().strip('"').strip("'")
            out[k] = v
    except OSError:
        pass
    return out


def find_exe(name: str):
    """shutil.which, plus the usual install folders (apps opened from the Dock don't get your shell PATH)."""
    import shutil
    found = shutil.which(name)
    if found:
        return found
    home = Path.home()
    exts = [".exe", ".cmd", ""] if os.name == "nt" else [""]
    for d in (home / ".local" / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin"), home / ".cargo" / "bin",
              home / ".hermes" / "hermes-agent" / "venv" / "bin", home / "AppData" / "Local" / "Programs" / "hermes"):
        for e in exts:
            p = d / (name + e)
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
    return None


def use_bundled_certs() -> None:
    """Point HTTPS at certifi's CA bundle when the system one can't be found.

    The standalone build (PyInstaller) and some Python installs on macOS ship without
    a usable certificate store, so Discord and Telegram connections fail with a
    certificate error. Never overrides a bundle the user set on purpose.
    """
    if os.environ.get("SSL_CERT_FILE"):
        return
    try:
        import ssl
        paths = ssl.get_default_verify_paths()
        if paths.cafile and os.path.exists(paths.cafile) and not getattr(__import__("sys"), "frozen", False):
            return
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()
    except Exception:
        pass
