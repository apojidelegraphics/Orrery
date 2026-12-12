"""`orrery setup`: wire Orrery into a Hermes install on macOS, Linux or Windows."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional

from . import store
from .paths import hermes_home, orrery_home

PLUGIN_NAME = "orrery-agent"
PLUGIN_SRC = Path(__file__).resolve().parent / "agent_plugin"
LAUNCHD_LABEL = "com.apoji.orrery"


def _profiles() -> List[Path]:
    d = hermes_home() / "profiles"
    return sorted(p for p in d.iterdir() if p.is_dir() and not p.name.startswith(".")) if d.is_dir() else []


def _hermes(profile: Path, *args: str) -> bool:
    exe = shutil.which("hermes")
    if not exe:
        return False
    env = dict(os.environ, HERMES_HOME=str(profile))
    try:
        r = subprocess.run([exe, *args], env=env, capture_output=True, text=True, timeout=60)
        return r.returncode == 0
    except Exception:
        return False


def orrery_command() -> List[str]:
    """How to launch orrery again (works for pip installs and standalone builds)."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    exe = shutil.which("orrery")
    return [exe] if exe else [sys.executable, "-m", "orrery"]


def install_plugin(say: Callable[[str], None], replace_live_status: bool = False) -> int:
    n = 0
    for prof in _profiles():
        dest = prof / "plugins" / PLUGIN_NAME
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        for f in PLUGIN_SRC.iterdir():
            if f.suffix in (".py", ".yaml"):
                shutil.copy2(f, dest / f.name)
        enabled = _hermes(prof, "plugins", "enable", PLUGIN_NAME)
        msg = f"{prof.name}: plugin installed" + ("" if enabled else " (enable it with: hermes plugins enable orrery-agent)")
        if replace_live_status and (prof / "plugins" / "live-status").is_dir():
            msg += "; live-status " + ("switched off" if _hermes(prof, "plugins", "disable", "live-status") else "found (switch it off by hand)")
        say(msg)
        n += 1
    return n


def remove_plugin(say: Callable[[str], None]) -> None:
    for prof in _profiles():
        _hermes(prof, "plugins", "disable", PLUGIN_NAME)
        dest = prof / "plugins" / PLUGIN_NAME
        if dest.exists():
            shutil.rmtree(dest)
            say(f"{prof.name}: plugin removed")


# ---------------------------------------------------------------- service
def install_service(say: Callable[[str], None]) -> bool:
    cmd = orrery_command() + ["daemon"]
    home = str(hermes_home())
    log = orrery_home() / "daemon.out"
    system = platform.system()
    try:
        if system == "Darwin":
            pl = Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
            pl.parent.mkdir(parents=True, exist_ok=True)
            args = "".join(f"<string>{c}</string>" for c in cmd)
            pl.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LAUNCHD_LABEL}</string>
  <key>ProgramArguments</key><array>{args}</array>
  <key>EnvironmentVariables</key><dict><key>HERMES_ROOT</key><string>{home}</string></dict>
  <key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>{log}</string><key>StandardErrorPath</key><string>{log}</string>
</dict></plist>
""", encoding="utf-8")
            subprocess.run(["launchctl", "unload", str(pl)], capture_output=True)
            ok = subprocess.run(["launchctl", "load", str(pl)], capture_output=True).returncode == 0
            say("Status daemon running (launchd)" if ok else "Couldn't load the launchd service; run: orrery daemon")
            return ok
        if system == "Windows":
            tr = " ".join(f'"{c}"' for c in cmd)
            ok = subprocess.run(["schtasks", "/Create", "/F", "/SC", "ONLOGON", "/TN", "Orrery", "/TR", tr],
                                capture_output=True).returncode == 0
            if ok:
                subprocess.run(["schtasks", "/Run", "/TN", "Orrery"], capture_output=True)
            say("Status daemon starts at log-in (Task Scheduler: Orrery)" if ok else "Couldn't create the scheduled task; run: orrery daemon")
            return ok
        unit = Path.home() / ".config" / "systemd" / "user" / "orrery.service"
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(f"[Unit]\nDescription=Orrery status daemon\n[Service]\nEnvironment=HERMES_ROOT={home}\n"
                        f"ExecStart={' '.join(cmd)}\nRestart=always\n[Install]\nWantedBy=default.target\n", encoding="utf-8")
        ok = all(subprocess.run(c, capture_output=True).returncode == 0 for c in
                 (["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", "orrery.service"]))
        say("Status daemon running (systemd --user)" if ok else "Couldn't start the systemd service; run: orrery daemon")
        return ok
    except FileNotFoundError:
        say("No service manager found; run: orrery daemon")
        return False


def remove_service(say: Callable[[str], None]) -> None:
    system = platform.system()
    if system == "Darwin":
        pl = Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
        subprocess.run(["launchctl", "unload", str(pl)], capture_output=True)
        if pl.exists():
            pl.unlink()
    elif system == "Windows":
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", "Orrery"], capture_output=True)
    else:
        subprocess.run(["systemctl", "--user", "disable", "--now", "orrery.service"], capture_output=True)
        u = Path.home() / ".config" / "systemd" / "user" / "orrery.service"
        if u.exists():
            u.unlink()
    say("Status daemon service removed")


def run(replace_live_status: bool = False, service: bool = False, remove: bool = False,
        say: Optional[Callable[[str], None]] = None) -> None:
    say = say or print
    if not hermes_home().is_dir():
        say(f"No Hermes home at {hermes_home()} — install Hermes first, or set HERMES_ROOT.")
        return
    if remove:
        remove_service(say)
        remove_plugin(say)
        say("Orrery is unhooked. Your statuses stay in ~/.hermes/orrery.")
        return
    n = install_plugin(say, replace_live_status)
    if n == 0:
        say("No profiles found under ~/.hermes/profiles.")
    if (hermes_home() / "shared" / "live-status.json").exists():
        try:
            done = store.import_live_status()
            if done:
                say("Imported default statuses: " + ", ".join(f"{k} ({v})" for k, v in done.items()))
        except Exception:
            pass
    if service or replace_live_status:
        install_service(say)
    else:
        say("Status daemon not started. When you're ready: orrery setup --replace-live-status")
    say("Restart your agents so they load the plugin:  hermes gateway restart")
