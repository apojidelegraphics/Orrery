"""Talk to Tailscale on this computer without hanging the app.

Orrery used to run `tailscale status --json` every time the Phone page opened. On some Macs that
command never answers when it's started by an app instead of Terminal (it waited 8 s and gave up),
so the page said "install Tailscale" even when it was installed and signed in.

Now:
1. Ask Tailscale's own local API first (the same thing its command uses), no command at all.
2. If that isn't possible, run the command with a clean environment and a longer wait.
3. Do it in the background and remember the answer, so the Phone page opens at once.
4. You can always type the address yourself (Settings → Phone), and Orrery uses that.
"""
from __future__ import annotations

import base64
import glob
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

MAC_APP = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
_LOCK = threading.Lock()
_CACHE: dict = {"at": 0.0, "value": None, "running": False}
FRESH = 60          # seconds an answer is good for


def exe() -> Optional[str]:
    from .util import find_exe
    e = find_exe("tailscale")
    if not e:
        for p in ("/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale", MAC_APP):
            if os.path.exists(p):
                return p
    return e


def clean_env() -> dict:
    """The environment a Terminal would give the command: no library paths from Orrery's bundle."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("DYLD_", "LD_", "PYTHON", "_MEI", "_PYI")) and k not in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE")}
    env.setdefault("HOME", str(Path.home()))
    env["TAILSCALE_BE_CLI"] = "1"        # 1.1.1: makes the Mac app's binary act as the command, not open its window
    env["PATH"] = ":".join(dict.fromkeys((env.get("PATH", "") + ":/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin").split(":")))
    return env


# ---------------------------------------------------------------- local API (no command)
def _proof() -> Optional[Tuple[int, str]]:
    """The port and password Tailscale leaves for programs of the same user (macOS app versions)."""
    home = str(Path.home())
    # App Store app: ~/Library/Group Containers/<team>.io.tailscale.ipn.macos/sameuserproof-PORT-TOKEN
    for f in glob.glob(os.path.join(home, "Library", "Group Containers", "*io.tailscale.ipn.macos*", "sameuserproof-*")) + \
            glob.glob(os.path.join(home, "Library", "Group Containers", "*io.tailscale.ipn.macos*", "*", "sameuserproof-*")):
        m = re.match(r"sameuserproof-(\d+)-(.+)$", os.path.basename(f))
        if m:
            return int(m.group(1)), m.group(2)
    # Standalone app: /Library/Tailscale/ipnport (a link to the port) + sameuserproof-PORT (holds the password)
    try:
        port = int(os.readlink("/Library/Tailscale/ipnport"))
        tok = Path(f"/Library/Tailscale/sameuserproof-{port}").read_text().strip()
        if tok:
            return port, tok
    except (OSError, ValueError):
        pass
    return None


SOCKETS = ("/var/run/tailscaled.socket", "/var/run/tailscale/tailscaled.sock", "/run/tailscale/tailscaled.sock")


def _sock() -> Optional[str]:
    return next((p for p in SOCKETS if os.path.exists(p)), None)


def _local_unix(sock: str, method: str, path: str, body: Optional[bytes], extra: Optional[dict], timeout: float):
    """1.1.1: the open-source tailscaled (Homebrew, Linux) answers on a Unix socket instead of a port."""
    import http.client
    import socket as _s

    class Conn(http.client.HTTPConnection):
        def connect(self):
            self.sock = _s.socket(_s.AF_UNIX, _s.SOCK_STREAM)
            self.sock.settimeout(timeout)
            self.sock.connect(sock)
    c = Conn("local-tailscaled.sock", timeout=timeout)
    try:
        c.request(method, f"/localapi/v0/{path}", body=body, headers={"Host": "local-tailscaled.sock", "Sec-Tailscale": "localapi", **(extra or {})})
        r = c.getresponse()
        data = r.read()
        if r.status >= 400:
            raise OSError(f"local API said {r.status}")
        return data, dict(r.getheaders())
    finally:
        c.close()


def _local(method: str, path: str, body: Optional[bytes] = None, extra: Optional[dict] = None, timeout: float = 6):
    pt = _proof()
    if not pt:
        sk = _sock()
        if sk:
            return _local_unix(sk, method, path, body, extra, timeout)
        raise LookupError("no local API")
    port, tok = pt
    h = {"Host": "local-tailscaled.sock", "Sec-Tailscale": "localapi",
         "Authorization": "Basic " + base64.b64encode(f":{tok}".encode()).decode()}
    h.update(extra or {})
    req = urllib.request.Request(f"http://127.0.0.1:{port}/localapi/v0/{path}", method=method, data=body, headers=h)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:  # noqa: S310 (localhost only)
        return r.read(), dict(r.headers)


def _status_local() -> dict:
    raw, _ = _local("GET", "status")
    st = json.loads(raw or b"{}")
    return {"backend": st.get("BackendState"), "dns": ((st.get("Self") or {}).get("DNSName") or "").rstrip("."), "via": "local API"}


def _serve_config_local() -> Tuple[dict, str]:
    raw, h = _local("GET", "serve-config")
    etag = h.get("Etag") or h.get("ETag") or ""
    return (json.loads(raw) if raw and raw.strip() not in (b"null", b"") else {}), etag


def _serve_local(port: int, dns: str, on: bool) -> None:
    cfg, etag = _serve_config_local()
    cfg = cfg or {}
    host = f"{dns}:443"
    if on:
        cfg.setdefault("TCP", {})["443"] = {"HTTPS": True}
        cfg.setdefault("Web", {})[host] = {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{port}"}}}
    else:
        (cfg.get("Web") or {}).pop(host, None)
        if not cfg.get("Web"):
            (cfg.get("TCP") or {}).pop("443", None)
    _local("POST", "serve-config", json.dumps(cfg).encode(),
           {"Content-Type": "application/json", **({"If-Match": etag} if etag else {})})


# ---------------------------------------------------------------- MagicDNS (no command, no app files)
def _own_ip() -> Optional[str]:
    """This computer's Tailscale address (100.64.0.0/10), from the route to Tailscale's DNS server. Sends nothing."""
    import ipaddress
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("100.100.100.100", 53))
            ip = s.getsockname()[0]
    except OSError:
        return None
    return ip if ipaddress.ip_address(ip) in ipaddress.ip_network("100.64.0.0/10") else None


def _dns_name(data: bytes, i: int) -> Tuple[str, int]:
    parts, jumped, end = [], False, i
    for _ in range(64):
        n = data[i]
        if n == 0:
            i += 1
            break
        if n & 0xC0 == 0xC0:
            if not jumped:
                end = i + 2
            i, jumped = ((n & 0x3F) << 8) | data[i + 1], True
            continue
        parts.append(data[i + 1:i + 1 + n].decode("ascii", "replace"))
        i += 1 + n
    return ".".join(parts), (end if jumped else i)


def _status_dns() -> dict:
    """1.1.1: ask Tailscale's own DNS (MagicDNS) for this computer's name. Works even when the command hangs."""
    import secrets
    import socket
    import struct
    ip = _own_ip()
    if not ip:
        raise LookupError("not on a tailnet")
    qname = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    qid = secrets.randbits(16)
    q = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(x)]) + x.encode() for x in qname.split(".")) + b"\0" + struct.pack(">HH", 12, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.sendto(q, ("100.100.100.100", 53))
        data, _ = s.recvfrom(2048)
    rid, flags, qd, an = struct.unpack(">HHHH", data[:8])
    if rid != qid or not an:
        raise LookupError("MagicDNS has no name for this computer")
    i = 12
    for _ in range(qd):
        _, i = _dns_name(data, i)
        i += 4
    for _ in range(an):
        _, i = _dns_name(data, i)
        typ, _cls, _ttl, ln = struct.unpack(">HHIH", data[i:i + 10])
        i += 10
        if typ == 12:
            name, _ = _dns_name(data, i)
            name = name.rstrip(".")
            if name.endswith(".ts.net"):
                return {"backend": "Running", "dns": name, "via": "MagicDNS"}
        i += ln
    raise LookupError("MagicDNS has no ts.net name for this computer")


# ---------------------------------------------------------------- the command
def _cmd(args, timeout: float = 20) -> subprocess.CompletedProcess:
    e = exe()
    if not e:
        raise FileNotFoundError("tailscale")
    return subprocess.run([e, *args], capture_output=True, text=True, timeout=timeout, env=clean_env(),
                          stdin=subprocess.DEVNULL)


def _status_cmd() -> dict:
    r = _cmd(["status", "--json"], timeout=20)
    st = json.loads(r.stdout or "{}")
    return {"backend": st.get("BackendState"), "dns": ((st.get("Self") or {}).get("DNSName") or "").rstrip("."),
            "via": "command", "status_err": (r.stderr or "").strip()[-300:]}


def _serving_text() -> str:
    try:
        cfg, _ = _serve_config_local()
        return json.dumps(cfg)
    except Exception:
        pass
    r = _cmd(["serve", "status", "--json"], timeout=20)
    return r.stdout or ""


# ---------------------------------------------------------------- what the app asks
def _probe(port: int) -> dict:
    out: dict = {"installed": bool(exe() or _proof() or _sock()), "at": time.time()}
    errs = []
    for how in (_status_local, _status_dns, _status_cmd):
        try:
            out.update(how())
            break
        except LookupError:
            continue
        except subprocess.TimeoutExpired:
            errs.append("Tailscale's command didn't answer in 20 seconds")
        except socket.timeout:
            errs.append("MagicDNS didn't answer")
        except FileNotFoundError:
            continue
        except (urllib.error.URLError, OSError, ValueError) as e:
            errs.append(f"{how.__name__.replace('_status_', '')}: {type(e).__name__}")
    if out.get("dns"):
        try:
            txt = _serving_text()
            out["serving"] = f"127.0.0.1:{port}" in txt or f"localhost:{port}" in txt
        except Exception as e:  # noqa: BLE001
            errs.append(f"serve status: {type(e).__name__}")
    if out.get("dns"):
        _remember(out["dns"])
    elif out.get("backend") in (None, "Running"):
        last = _remembered()                 # 1.1.1: Tailscale didn't answer this time: use the address it gave before
        if last:
            out.update(dns=last, remembered=True)
            try:
                txt = _serving_text()
                out["serving"] = f"127.0.0.1:{port}" in txt or f"localhost:{port}" in txt
            except Exception:  # noqa: BLE001
                pass
            return out
    if errs and not out.get("dns"):
        out["error"] = "; ".join(errs)
    return out


def _last_path() -> Path:
    from .paths import orrery_home
    return orrery_home() / "state" / "tailscale-last.json"


def _remember(dns: str) -> None:
    try:
        p = _last_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"dns": dns, "at": time.time()}), encoding="utf-8")
    except OSError:
        pass


def _remembered(max_days: int = 60) -> Optional[str]:
    try:
        d = json.loads(_last_path().read_text(encoding="utf-8"))
        if time.time() - float(d.get("at") or 0) < max_days * 86400 and re.fullmatch(r"[A-Za-z0-9.-]+\.ts\.net", d.get("dns") or ""):
            return d["dns"]
    except (OSError, ValueError, TypeError):
        pass
    return None


def status(port: int, force: bool = False, wait: float = 0.0) -> dict:
    """The last answer at once; a new check runs in the background when it's old (or when forced)."""
    with _LOCK:
        stale = force or _CACHE["value"] is None or time.time() - _CACHE["at"] > FRESH
        if stale and not _CACHE["running"]:
            _CACHE["running"] = True

            def run():
                try:
                    v = _probe(port)
                except Exception as e:  # noqa: BLE001
                    v = {"installed": bool(exe()), "error": type(e).__name__, "at": time.time()}
                with _LOCK:
                    _CACHE.update(value=v, at=time.time(), running=False)
            threading.Thread(target=run, daemon=True).start()
    end = time.time() + wait
    while wait and time.time() < end:
        with _LOCK:
            if not _CACHE["running"]:
                break
        time.sleep(0.1)
    with _LOCK:
        v = dict(_CACHE["value"] or {"installed": bool(exe() or _proof())})
        v["checking"] = _CACHE["running"]
    return v


def serve(port: int, on: bool = True) -> dict:
    """Share (or stop sharing) Orrery's phone API on the tailnet. Returns {ok, error?, enable_url?, command?}."""
    st = status(port, wait=25)
    dns = st.get("dns")
    if dns:
        try:
            _serve_local(port, dns, on)
            status(port, force=True, wait=10)
            return {"ok": True}
        except LookupError:
            pass
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            link = re.search(r"https://login\.tailscale\.com/\S+", msg)
            if link:
                return {"ok": False, "enable_url": link.group(0).rstrip(".,"),
                        "error": "Tailscale needs one switch flipped first: open the link, turn on Serve (and HTTPS), then press Share again."}
        except Exception:  # noqa: BLE001
            pass
    args = ["serve", "--bg", str(port)] if on else ["serve", "--https=443", "off"]
    manual = f"{MAC_APP if exe() == MAC_APP else 'tailscale'} {' '.join(args)}"
    try:
        r = _cmd(args, timeout=25)
        msg, code = (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired as e:
        msg = "".join(x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "") for x in (e.stdout, e.stderr))
        code = -1
    except FileNotFoundError:
        return {"ok": False, "error": "Tailscale isn't installed. Get it from tailscale.com, sign in, then try again."}
    link = re.search(r"https://login\.tailscale\.com/\S+", msg or "")
    if link:
        return {"ok": False, "enable_url": link.group(0).rstrip(".,"),
                "error": "Tailscale needs one switch flipped first: open the link, turn on Serve (and HTTPS), then press Share again."}
    if code != 0:
        return {"ok": False, "command": manual,
                "error": "Tailscale didn't answer Orrery. Run this once in Terminal instead, then press Check again."}
    status(port, force=True, wait=10)
    return {"ok": True}
