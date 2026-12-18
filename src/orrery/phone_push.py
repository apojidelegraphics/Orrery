"""Phone notifications the way Nexus '28 does them: Web Push, sent by this computer itself (no server, no
third-party app). The Orrery phone app (added to the Home Screen) subscribes once; Orrery encrypts each
notification for that phone only (RFC 8291) and signs it with this computer's own VAPID key (RFC 8292).

Keys live in ~/.hermes/orrery/state/push_vapid.json (readable only by you); phones in push_subs.json."""
from __future__ import annotations

import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request
from typing import List, Optional
from urllib.parse import urlparse

from .info import config, save_config
from .paths import state_dir
from .util import read_json, write_json

DEFAULT = {"on": True, "quiet": True}
SUBJECT = "https://github.com/apojidelegraphics/orrery"
URGENT = {"routine_failed", "budget_over", "gateway", "health"}


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _crypto():
    try:
        from cryptography.hazmat.primitives import hashes, serialization  # noqa: F401
        from cryptography.hazmat.primitives.asymmetric import ec  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------- keys and phones
def _keys() -> dict:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    path = state_dir() / "push_vapid.json"
    k = read_json(path, default=None) or {}
    if not k.get("private") or not k.get("public"):
        priv = ec.generate_private_key(ec.SECP256R1())
        raw = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        d = priv.private_numbers().private_value.to_bytes(32, "big")
        k = {"private": _b64u(d), "public": _b64u(raw), "made": time.time()}
        write_json(path, k)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return k


def public_key() -> Optional[str]:
    return _keys()["public"] if _crypto() else None


def _subs_path():
    return state_dir() / "push_subs.json"


def phones() -> List[dict]:
    return [s for s in (read_json(_subs_path(), default=None) or []) if isinstance(s, dict) and s.get("endpoint")]


def _save_phones(items: List[dict]) -> None:
    write_json(_subs_path(), items)
    try:
        os.chmod(_subs_path(), 0o600)
    except OSError:
        pass


def subscribe(sub: dict, device: str = "") -> dict:
    ep = str((sub or {}).get("endpoint") or "")
    keys = (sub or {}).get("keys") or {}
    if not ep.startswith("https://") or not keys.get("p256dh") or not keys.get("auth"):
        raise ValueError("That isn't a push subscription")
    items = [s for s in phones() if s["endpoint"] != ep]
    items.append({"endpoint": ep, "keys": {"p256dh": str(keys["p256dh"]), "auth": str(keys["auth"])},
                  "device": (device or "Phone")[:60], "added": time.time()})
    _save_phones(items[-10:])
    return settings()


def unsubscribe(endpoint: str = "", device_index: Optional[int] = None) -> dict:
    items = phones()
    if device_index is not None and 0 <= device_index < len(items):
        items.pop(device_index)
    else:
        items = [s for s in items if s["endpoint"] != endpoint]
    _save_phones(items)
    return settings()


# ---------------------------------------------------------------- settings
def settings() -> dict:
    s = dict(DEFAULT, **{k: v for k, v in ((config().get("notifications") or {}).get("phone") or {}).items() if k in DEFAULT})
    s["phones"] = [{"device": p.get("device") or "Phone", "added": p.get("added"), "service": urlparse(p["endpoint"]).hostname}
                   for p in phones()]
    s["ready"] = _crypto()
    s["key"] = public_key() if s["ready"] else None
    return s


def save(body: dict) -> dict:
    c = config()
    n = c.get("notifications") or {}
    cur = dict(DEFAULT, **{k: v for k, v in (n.get("phone") or {}).items() if k in DEFAULT})
    for k in DEFAULT:
        if k in body:
            cur[k] = bool(body[k])
    n["phone"] = cur
    c["notifications"] = n
    save_config(c)
    return settings()


# ---------------------------------------------------------------- RFC 8291 + 8292
def _encrypt(sub: dict, payload: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    ua_pub = _unb64u(sub["keys"]["p256dh"])
    auth = _unb64u(sub["keys"]["auth"])
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub)
    as_priv = ec.generate_private_key(ec.SECP256R1())
    as_pub = as_priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = as_priv.exchange(ec.ECDH(), ua_key)
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\x00" + ua_pub + as_pub).derive(shared)
    salt = os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    body = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack("!I", 4096) + bytes([len(as_pub)]) + as_pub + body


def _vapid(endpoint: str) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    k = _keys()
    u = urlparse(endpoint)
    head = _b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    claims = _b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": SUBJECT}).encode())
    priv = ec.derive_private_key(int.from_bytes(_unb64u(k["private"]), "big"), ec.SECP256R1())
    r, s = decode_dss_signature(priv.sign(f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256())))
    jwt = f"{head}.{claims}.{_b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
    return f"vapid t={jwt}, k={k['public']}"


def _post(sub: dict, data: dict, urgent: bool = False) -> int:
    body = _encrypt(sub, json.dumps(data).encode())
    req = urllib.request.Request(sub["endpoint"], data=body, method="POST", headers={
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "3600",
        "Urgency": "high" if urgent else "normal", "Authorization": _vapid(sub["endpoint"])})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:  # noqa: BLE001
        return 0


def send(title: str, body: str = "", kind: str = "", view: str = "") -> int:
    """Send to every phone. Returns how many got it. Phones that unsubscribed are forgotten."""
    if not _crypto():
        return 0
    data = {"title": (title or "Orrery")[:80], "body": (body or "")[:180], "kind": kind, "tag": kind or "orrery",
            "url": "./" + (f"#{view}" if view else "")}
    sent, gone = 0, []
    for s in phones():
        code = _post(s, data, kind in URGENT)
        if 200 <= code < 300:
            sent += 1
        elif code in (404, 410):
            gone.append(s["endpoint"])
    if gone:
        _save_phones([s for s in phones() if s["endpoint"] not in gone])
    return sent


def pump() -> int:
    """Push events the phones haven't had yet. Called from the status service loop."""
    s = settings()
    path = state_dir() / "_phone_push.json"
    st = read_json(path, default=None) or {}
    from .events import feed
    if not s["on"] or not s["phones"] or not s["ready"]:
        st["cursor"] = None
        write_json(path, st)
        return 0
    if st.get("cursor") is None:                 # first time on: start from now, no flood of old news
        st["cursor"] = feed(None)["cursor"]
        write_json(path, st)
        return 0
    f = feed(int(st["cursor"]), include_quiet=not s["quiet"])
    n = 0
    for e in f["events"][-10:]:
        n += send(e.get("title", "Orrery"), e.get("body", ""), e.get("kind", ""), e.get("view", "")) > 0
    st["cursor"] = f["cursor"]
    write_json(path, st)
    return n
