"""Sign in with your Nexus account (Apoji Group), so Orrery settings follow you and your phone can connect by signing in.

Talks to the Nexus Supabase project with its *publishable* key: that key is public by design (it's in the
Nexus website too) and every row is protected by row level security, so you only ever see your own.

The session (access + refresh token) is kept in ~/.hermes/orrery/account.json, readable only by you.
Nothing here returns, prints or logs a token or a password.
"""
from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.request
from typing import Optional

from .paths import orrery_home
from .util import read_json

NEXUS_URL = os.environ.get("ORRERY_NEXUS_URL", "https://yzbnxpkuhlxsuwzbjifx.supabase.co")
NEXUS_KEY = os.environ.get("ORRERY_NEXUS_KEY", "sb_publishable_LY-EZORCvEQqW6AeQC5a8w_Z7wmeyjn")
SIGNUP_URL = "https://apojidelegraphics.github.io/Nexus-28/try/"
SYNC_KEYS = ("rings", "orbit", "roles", "notifications", "menubar")     # from config.json


class AccountError(Exception):
    pass


def _path():
    return orrery_home() / "account.json"


def _save(data: Optional[dict]) -> None:
    p = _path()
    if data is None:
        if p.exists():
            p.unlink()
        return
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(p)


def _http(method: str, path: str, body=None, token: Optional[str] = None, extra: Optional[dict] = None, timeout: float = 15):
    from .util import use_bundled_certs
    use_bundled_certs()
    h = {"apikey": NEXUS_KEY, "Content-Type": "application/json", "User-Agent": "Orrery"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    h.update(extra or {})
    req = urllib.request.Request(NEXUS_URL + path, method=method, headers=h,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https host)
            raw = r.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as e:
        try:
            info = json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            info = {}
        msg = info.get("error_description") or info.get("msg") or info.get("message") or info.get("error") or ""
        if e.code in (400, 401) and "grant_type=password" in path:
            raise AccountError("That email and password didn't match a Nexus account")
        if e.code == 404 and path.startswith("/rest/"):
            raise AccountError("Sync isn't set up on the Nexus server yet (run supabase/orrery_sync.sql once)")
        raise AccountError(msg or f"Nexus answered with an error ({e.code})")
    except (urllib.error.URLError, OSError, socket.timeout):
        raise AccountError("Couldn't reach Nexus. Check your internet connection.")


def _store_session(s: dict) -> dict:
    user = s.get("user") or {}
    data = {"access_token": s["access_token"], "refresh_token": s["refresh_token"],
            "expires_at": time.time() + int(s.get("expires_in") or 3600) - 60,
            "user_id": user.get("id"), "email": user.get("email")}
    _save(data)
    return data


def sign_in(email: str, password: str) -> dict:
    email = str(email or "").strip()
    if not email or not password:
        raise AccountError("Enter your Nexus email and password")
    s = _http("POST", "/auth/v1/token?grant_type=password", {"email": email, "password": password})
    if not s or not s.get("access_token"):
        raise AccountError("Nexus didn't sign you in")
    _store_session(s)
    return status()


def sign_out() -> None:
    acc = read_json(_path(), default=None)
    if acc and acc.get("access_token"):
        try:
            _http("POST", "/auth/v1/logout", {}, acc["access_token"], timeout=8)
        except AccountError:
            pass
    _save(None)


def _token() -> Optional[str]:
    acc = read_json(_path(), default=None)
    if not acc or not acc.get("refresh_token"):
        return None
    if time.time() < float(acc.get("expires_at") or 0):
        return acc["access_token"]
    try:
        s = _http("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": acc["refresh_token"]})
    except AccountError:
        return None
    if not s or not s.get("access_token"):
        return None
    s.setdefault("user", {"id": acc.get("user_id"), "email": acc.get("email")})
    return _store_session(s)["access_token"]


def status() -> dict:
    """Who's signed in (no tokens). Profile details come from the Nexus profiles table."""
    acc = read_json(_path(), default=None)
    if not acc:
        return {"signed_in": False, "signup_url": SIGNUP_URL}
    out = {"signed_in": True, "email": acc.get("email"), "user_id": acc.get("user_id"), "signup_url": SIGNUP_URL}
    tok = _token()
    if not tok:
        out.update(signed_in=False, expired=True)
        return out
    try:
        rows = _http("GET", f"/rest/v1/profiles?id=eq.{acc.get('user_id')}&select=username,nickname,avatar_url", token=tok) or []
        if rows:
            out.update({k: rows[0].get(k) for k in ("username", "nickname", "avatar_url")})
    except AccountError:
        pass
    try:
        row = (_http("GET", f"/rest/v1/orrery_sync?user_id=eq.{acc.get('user_id')}&select=updated_at,device,phone", token=tok) or [None])[0]
        out["synced_at"] = row.get("updated_at") if row else None
        out["synced_from"] = row.get("device") if row else None
        out["phone_signin"] = bool(row and row.get("phone"))
        out["sync_ready"] = True
    except AccountError as e:
        out["sync_ready"] = False
        out["sync_error"] = str(e)
    return out


# ------------------------------------------------------------------ settings sync
def _bundle() -> dict:
    from . import store
    from .info import config
    from .templates import user_templates
    c = config()
    st = store.load()
    return {"config": {k: c[k] for k in SYNC_KEYS if k in c},
            "statuses": {"rotate_minutes": st.get("rotate_minutes"), "presence": st.get("presence"),
                         "defaults": {n: a.get("defaults", []) for n, a in st.get("agents", {}).items()}},
            "templates": user_templates(), "version": 1}


def push(phone: Optional[dict] = None, keep_phone: bool = True) -> dict:
    """Upload this Mac's Orrery settings to your account."""
    tok = _token()
    acc = read_json(_path(), default=None)
    if not tok or not acc:
        raise AccountError("Sign in first")
    row = {"user_id": acc["user_id"], "settings": _bundle(), "device": socket.gethostname()[:60],
           "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if phone is not None or not keep_phone:
        row["phone"] = phone
    _http("POST", "/rest/v1/orrery_sync?on_conflict=user_id", [row], tok,
          {"Prefer": "resolution=merge-duplicates,return=minimal"})
    return status()


def pull() -> dict:
    """Bring your account's Orrery settings onto this Mac (rings, roles, statuses, templates)."""
    from . import store
    from .info import config, save_config
    from .templates import save_template
    tok = _token()
    acc = read_json(_path(), default=None)
    if not tok or not acc:
        raise AccountError("Sign in first")
    rows = _http("GET", f"/rest/v1/orrery_sync?user_id=eq.{acc['user_id']}&select=settings", token=tok) or []
    if not rows:
        raise AccountError("Nothing saved to your account yet. Upload from a Mac first.")
    s = rows[0].get("settings") or {}
    c = config()
    for k, v in (s.get("config") or {}).items():
        if k in SYNC_KEYS:
            c[k] = v
    save_config(c)
    st = s.get("statuses") or {}
    data = store.load()
    if st.get("rotate_minutes"):
        data["rotate_minutes"] = st["rotate_minutes"]
    if st.get("presence"):
        data["presence"] = st["presence"]
    for n, lines in (st.get("defaults") or {}).items():
        data["agents"].setdefault(n, {})["defaults"] = [str(x)[:store.MAX_LEN] for x in lines][:50]
    store.save(data)
    for t in s.get("templates") or []:
        try:
            save_template(t)
        except ValueError:
            pass
    return status()


def set_phone_signin(on: bool, url: Optional[str], key: Optional[str]) -> dict:
    """Let your phone connect by signing in: stores your Tailscale address and Orrery key in your account
    (only you can read it). Off removes them again."""
    if on and not (url and key):
        raise AccountError("Share Orrery with your phone first (Phone page), then turn this on")
    return push(phone={"url": url, "key": key} if on else None, keep_phone=False)
