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
_WHICH = shutil.which


def _profiles() -> List[Path]:
    d = hermes_home() / "profiles"
    return sorted(p for p in d.iterdir() if p.is_dir() and not p.name.startswith(".")) if d.is_dir() else []


def _hermes(profile: Path, *args: str) -> bool:
    from .util import find_exe
    exe = find_exe("hermes") if shutil.which is _WHICH else shutil.which("hermes")
    if not exe:
        return False
    env = dict(os.environ, HERMES_HOME=str(profile))
    try:
        r = subprocess.run([exe, *args], env=env, capture_output=True, text=True, timeout=60)
        return r.returncode == 0
    except Exception:
        return False


APP_CORE = Path("/Applications/Orrery.app/Contents/Resources/bin/orrery")


def _same_version(exe: str) -> bool:
    from . import __version__
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30)
        return r.returncode == 0 and r.stdout.strip().split()[-1] == __version__
    except Exception:
        return False


def orrery_command() -> List[str]:
    """How to launch this same orrery again, for the background service.

    Standalone build -> itself. Otherwise the copy inside Orrery.app, then an `orrery`
    on PATH, but only if it's this version (an old download would bring back old bugs).
    """
    if getattr(sys, "frozen", False):
        return [sys.executable]
    if platform.system() == "Darwin" and APP_CORE.is_file() and _same_version(str(APP_CORE)):
        return [str(APP_CORE)]
    exe = shutil.which("orrery")
    if exe and _same_version(exe):
        return [exe]
    return [sys.executable, "-m", "orrery"]


def _service_env() -> dict:
    """Extra environment for the service: where Hermes lives, and where the source is when run from a checkout."""
    env = {"HERMES_ROOT": str(hermes_home())}
    if orrery_command()[1:2] == ["-m"]:
        env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
    return env


def _manifest_name(plugin_dir: Path) -> Optional[str]:
    try:
        for line in (plugin_dir / "plugin.yaml").read_text(encoding="utf-8").splitlines():
            if line.startswith("name:"):
                return line.split(":", 1)[1].strip().strip("\"'") or None
    except OSError:
        pass
    return None


def disable_live_status(prof: Path) -> bool:
    """Switch off the older live-status plugin in one profile. Tries its manifest name, then its folder name."""
    d = prof / "plugins" / "live-status"
    names = [n for n in (_manifest_name(d), "live-status", "live_status") if n]
    for n in dict.fromkeys(names):
        if _hermes(prof, "plugins", "disable", n):
            return True
    return False


def restart_gateway(say: Callable[[str], None]) -> bool:
    from .util import find_exe
    exe = find_exe("hermes")
    if not exe:
        say("Couldn't find the hermes command; run: hermes gateway restart")
        return False
    try:
        ok = subprocess.run([exe, "gateway", "restart"], capture_output=True, text=True, timeout=180).returncode == 0
    except Exception:
        ok = False
    say("Restarted your agents (hermes gateway restart)" if ok else "The gateway restart didn't finish; run: hermes gateway restart")
    return ok


def install_plugin(say: Callable[[str], None], replace_live_status: bool = False, only: Optional[str] = None) -> int:
    n = 0
    for prof in _profiles():
        if only and prof.name != only:
            continue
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
            msg += "; live-status " + ("switched off" if disable_live_status(prof) else
                                       "still on (switch it off: hermes plugins, then untick live-status)")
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
    extra = _service_env()
    log = orrery_home() / "daemon.out"
    system = platform.system()
    try:
        if system == "Darwin":
            pl = Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
            pl.parent.mkdir(parents=True, exist_ok=True)
            from xml.sax.saxutils import escape
            args = "".join(f"<string>{escape(c)}</string>" for c in cmd)
            envxml = "".join(f"<key>{k}</key><string>{escape(v)}</string>" for k, v in extra.items())
            pl.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LAUNCHD_LABEL}</string>
  <key>ProgramArguments</key><array>{args}</array>
  <key>EnvironmentVariables</key><dict>{envxml}</dict>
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
        envs = "".join(f"Environment={k}={v}\n" for k, v in extra.items())
        unit.write_text(f"[Unit]\nDescription=Orrery status daemon\n[Service]\n{envs}"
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
        say: Optional[Callable[[str], None]] = None, restart: bool = False) -> None:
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
    if replace_live_status:
        import time
        from .util import write_json
        write_json(orrery_home() / "takeover.json", {"at": time.time()})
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
    if restart:
        restart_gateway(say)
    else:
        say("Restart your agents so they load the plugin:  hermes gateway restart")
