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
    _USE.update(at=0, value=None)
    try:
        (orrery_home() / "state" / "nexus-usage.json").unlink()
    except OSError:
        pass


class _Lock:
    """1.1.2: one refresh at a time across Orrery's processes (the app and the background service share the
    sign-in, and Nexus gives a new refresh token each time: two refreshing together signed one of them out)."""
    def __enter__(self):
        self.f = open(orrery_home() / ".account.lock", "a+")
        try:
            import fcntl
            fcntl.flock(self.f, fcntl.LOCK_EX)
        except (ImportError, OSError):
            pass
        return self

    def __exit__(self, *a):
        try:
            import fcntl
            fcntl.flock(self.f, fcntl.LOCK_UN)
        except (ImportError, OSError):
            pass
        self.f.close()


LAST_ERROR = {"msg": None}


def _token() -> Optional[str]:
    acc = read_json(_path(), default=None)
    if not acc or not acc.get("refresh_token"):
        return None
    if time.time() < float(acc.get("expires_at") or 0):
        return acc["access_token"]
    orrery_home().mkdir(parents=True, exist_ok=True)
    with _Lock():
        acc = read_json(_path(), default=None) or {}          # another process may have refreshed while we waited
        if not acc.get("refresh_token"):
            return None
        if time.time() < float(acc.get("expires_at") or 0):
            return acc["access_token"]
        try:
            s = _http("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": acc["refresh_token"]})
        except AccountError as e:
            LAST_ERROR["msg"] = str(e)
            return None
        if not s or not s.get("access_token"):
            LAST_ERROR["msg"] = "Nexus didn't renew the sign-in"
            return None
        LAST_ERROR["msg"] = None
        s.setdefault("user", {"id": acc.get("user_id"), "email": acc.get("email")})
        return _store_session(s)["access_token"]


def _why_no_token() -> str:
    m = LAST_ERROR["msg"] or ""
    if "reach" in m:
        return "Couldn't reach Nexus from your computer just now. Showing the last numbers it got."
    return "Your Nexus sign-in on your computer ran out. Sign in again on your computer: Settings → Nexus account."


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


# ------------------------------------------------------------------ your Nexus usage (read-only)
_USE: dict = {"at": 0.0, "value": None}


def nexus_usage(refresh: bool = False, days: int = 30) -> dict:
    """What you've used in Nexus '28, read with your own sign-in (row level security shows only your rows).

    Messages by model, Test Run (main / extra / searches a day), voice typing, Axiom minutes, which apps you
    used on which days, and the totals the desktop app keeps (chats, streak, points)."""
    if not refresh and _USE["value"] is not None and time.time() - _USE["at"] < 300:
        return _USE["value"]
    acc = read_json(_path(), default=None)
    if not acc:
        return {"signed_in": False}
    tok = _token()
    if not tok:                                   # 1.1.2: say why, and show the last numbers instead of "sign in"
        last = read_json(orrery_home() / "state" / "nexus-usage.json", default=None)
        if last and last.get("signed_in"):
            return dict(last, stale=True, note=_why_no_token())
        return {"signed_in": False, "email": acc.get("email"), "error": _why_no_token()}
    uid = acc.get("user_id")
    since = time.strftime("%Y-%m-%d", time.localtime(time.time() - (days - 1) * 86400))

    def get(path):
        try:
            return _http("GET", path, token=tok) or []
        except AccountError:
            return []
    chat = get(f"/rest/v1/chat_usage?user_id=eq.{uid}&select=assistant_name,count,updated_at")
    tryu = get(f"/rest/v1/try_usage?user_id=eq.{uid}&day=gte.{since}&select=day,main,extra,searches")
    stt = get(f"/rest/v1/stt_usage?user_id=eq.{uid}&day=gte.{since}&select=day,calls,seconds")
    apex = get(f"/rest/v1/apex_usage?user_id=eq.{uid}&created_at=gte.{since}&select=seconds,model,created_at&limit=2000")
    act = get(f"/rest/v1/app_activity?user_id=eq.{uid}&day=gte.{since}&select=day,source,version,pings")
    stats = get(f"/rest/v1/user_stats?user_id=eq.{uid}&select=device,data,updated_at")

    day_list = [time.strftime("%Y-%m-%d", time.localtime(time.time() - (days - 1 - i) * 86400)) for i in range(days)]
    blank = lambda: {d: 0 for d in day_list}  # noqa: E731
    msgs, voice, axiom = blank(), blank(), blank()
    for r in tryu:
        if r.get("day") in msgs:
            msgs[r["day"]] += int(r.get("main") or 0) + int(r.get("extra") or 0)
    for r in stt:
        if r.get("day") in voice:
            voice[r["day"]] += int(r.get("seconds") or 0)
    for r in apex:
        d = str(r.get("created_at") or "")[:10]
        if d in axiom:
            axiom[d] += int(r.get("seconds") or 0)
    apps: dict = {}
    for r in act:
        src = r.get("source") or "app"
        a = apps.setdefault(src, {"source": src, "days": 0, "pings": 0, "version": r.get("version"), "last": None})
        a["days"] += 1
        a["pings"] += int(r.get("pings") or 0)
        if not a["last"] or r.get("day", "") > a["last"]:
            a["last"], a["version"] = r.get("day"), r.get("version")
    active = sorted({r.get("day") for r in act if r.get("day")})
    tot = {"chats": 0, "typed": 0, "voice": 0, "points": 0, "streak": 0, "best_streak": 0}
    for r in stats:
        d = r.get("data") or {}
        for k, src in (("chats", "chats"), ("typed", "typed"), ("voice", "voice"), ("points", "points")):
            tot[k] += int(d.get(src) or 0)
        tot["streak"] = max(tot["streak"], int(d.get("streak") or 0))
        tot["best_streak"] = max(tot["best_streak"], int(d.get("bestStreak") or 0))
    today, week = day_list[-1], set(day_list[-7:])
    out = {"signed_in": True, "days": days,
           "today": {"messages": msgs[today], "voice_s": voice[today], "axiom_s": axiom[today], "active": today in active},
           "week": {"messages": sum(msgs[d] for d in week), "voice_s": sum(voice[d] for d in week),
                    "axiom_s": sum(axiom[d] for d in week), "active_days": sum(1 for d in active if d in week)},
           "daily": [{"date": d, "messages": msgs[d], "voice_s": voice[d], "axiom_s": axiom[d], "active": d in active} for d in day_list],
           "models": sorted([{"name": r.get("assistant_name") or "?", "count": int(r.get("count") or 0)} for r in chat], key=lambda x: -x["count"]),
           "apps": sorted(apps.values(), key=lambda x: -x["days"]), "totals": tot, "devices": len(stats),
           "at": time.time()}
    _USE.update(at=time.time(), value=out)
    try:
        from .util import write_json
        write_json(orrery_home() / "state" / "nexus-usage.json", out)
    except OSError:
        pass
    return out
