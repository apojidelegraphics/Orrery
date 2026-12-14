"""Every chat platform Hermes can talk on, what each one needs, and connecting an agent to one.

The list comes from the installed Hermes (its platform plugin manifests), so new platforms show up
without an Orrery update. If those can't be read, Orrery uses the snapshot in _platform_catalog.

Secrets (bot tokens, passwords) are written straight into the agent's own .env and never returned,
printed or logged. Reading code only ever reports *which* settings are filled in.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

from ._platform_catalog import CATALOG
from .paths import hermes_home
from .util import read_env

# The order people usually want them in; anything else follows alphabetically.
FIRST = ("discord", "telegram", "slack", "whatsapp", "bluebubbles", "photon", "signal", "matrix", "email",
         "teams", "google_chat", "mattermost", "sms", "line", "whatsapp_cloud", "irc", "ntfy", "simplex")

# Where Orrery can also show a status (the rest only chat).
STATUS_SUPPORT = {"discord": "Custom status and the green/idle dot", "telegram": "Bot bio"}

# Discord permissions for the invite link: view channels, send messages (and in threads), create
# public threads, embed links, attach files, read history, add reactions, use slash commands.
DISCORD_PERMISSIONS = 311385246784

GUIDES: Dict[str, List[str]] = {
    "discord": [
        "Open the Discord Developer Portal and click <b>New Application</b>. The name you give it is the bot's name.",
        "Go to <b>Bot</b> → <b>Reset Token</b>, then copy the token.",
        "On the same page, turn on <b>Message Content Intent</b> and <b>Server Members Intent</b>, then save.",
        "Paste the token below and press <b>Check</b>. Orrery then gives you the link to invite the bot to your server.",
        "Your user ID lets you talk to it: in Discord, Settings → Advanced → <b>Developer Mode</b>, then right-click your name → <b>Copy User ID</b>.",
    ],
    "telegram": [
        "In Telegram, open <b>@BotFather</b> and send <code>/newbot</code>.",
        "Pick a name and a username ending in <code>bot</code>. BotFather replies with a token.",
        "Paste the token below and press <b>Check</b>.",
        "Your user ID: message <b>@userinfobot</b> and it replies with your numeric ID.",
    ],
    "slack": [
        "Go to api.slack.com/apps → <b>Create New App</b> → From scratch, and pick your workspace.",
        "<b>Socket Mode</b>: turn it on and make an app-level token with <code>connections:write</code> (starts with <code>xapp-</code>).",
        "<b>OAuth &amp; Permissions</b>: add bot scopes <code>chat:write</code>, <code>app_mentions:read</code>, <code>im:history</code>, <code>im:read</code>, <code>im:write</code>, <code>users:read</code>, then install it. Copy the Bot token (<code>xoxb-</code>).",
        "<b>Event Subscriptions</b>: turn on and subscribe to <code>app_mention</code> and <code>message.im</code>.",
    ],
    "whatsapp": [
        "Hermes links WhatsApp like WhatsApp Web: it shows a QR code the first time the agent starts.",
        "Turn it on below, restart your agents, then run <code>hermes -p NAME gateway setup</code> in Terminal once to scan the code.",
    ],
    "whatsapp_cloud": [
        "Needs a WhatsApp Business account in Meta for Developers (developers.facebook.com → My Apps → WhatsApp).",
        "Copy the <b>Phone number ID</b> and a permanent <b>access token</b> from the WhatsApp → API Setup page.",
    ],
    "bluebubbles": [
        "Install the BlueBubbles server on a Mac signed in to iMessage (bluebubbles.app).",
        "Copy its server address and password from BlueBubbles → Settings → API.",
    ],
    "photon": [
        "Sign in at app.photon.codes and make a project for your iMessage line.",
        "Copy the project ID and project secret.",
    ],
    "signal": [
        "Signal needs signal-cli running as a small server (github.com/AsamK/signal-cli), linked to a phone number.",
        "Enter its address (e.g. <code>http://127.0.0.1:8080</code>) and the phone number it uses.",
    ],
    "matrix": [
        "Make a Matrix account for the agent on your homeserver.",
        "Get its access token (Element: Settings → Help &amp; About → Access token) and enter the homeserver address.",
    ],
    "email": [
        "Use a separate mailbox for the agent. For Gmail or iCloud, make an <b>app password</b> instead of your normal one.",
        "Enter the address, the app password and the SMTP server (e.g. <code>smtp.gmail.com</code>).",
    ],
    "teams": [
        "In the Azure portal, register a bot (Azure Bot) and note the app (client) ID, a client secret and your tenant ID.",
    ],
    "google_chat": [
        "In Google Cloud, enable the Chat API, make a service account and download its JSON key. Paste the JSON below.",
    ],
    "mattermost": [
        "In Mattermost: Integrations → Bot Accounts → Add Bot Account, then copy the bot token.",
        "Enter your server address too (e.g. <code>https://chat.example.com</code>).",
    ],
    "sms": ["Make a Twilio account, buy a phone number, and copy the Account SID and Auth Token from the Twilio console."],
    "line": ["In the LINE Developers console, make a Messaging API channel and copy its access token and channel secret."],
    "irc": ["Enter the server, the channel to join and the nickname the agent should use."],
    "ntfy": ["Pick a topic name on ntfy.sh (or your own ntfy server). Anyone who knows the topic can write to it, so make it hard to guess."],
    "simplex": ["Run simplex-chat with its WebSocket server on, then enter its address (e.g. <code>ws://127.0.0.1:5225</code>)."],
}


# ------------------------------------------------------------------ catalog
def _hermes_plugin_dirs() -> List[Path]:
    """Where the installed Hermes keeps its platform plugins."""
    out = []
    root = hermes_home()
    for base in (root / "hermes-agent", Path(os.environ.get("HERMES_AGENT_DIR", "")) if os.environ.get("HERMES_AGENT_DIR") else None):
        if base and (base / "plugins" / "platforms").is_dir():
            out.append(base / "plugins" / "platforms")
    for user in (root / "plugins", root / "plugins" / "platforms"):
        if user.is_dir():
            out.append(user)
    return out


def _scalar(v: str):
    v = v.strip()
    if v.startswith(("'", '"')) and v.endswith(v[0]) and len(v) >= 2:
        return v[1:-1]
    if v.lower() in ("true", "yes"):
        return True
    if v.lower() in ("false", "no"):
        return False
    return v


def parse_manifest(text: str) -> Optional[dict]:
    """Just enough YAML for a platform plugin.yaml: label, kind and the two env lists. No YAML library needed."""
    top: dict = {}
    lists: Dict[str, list] = {"requires_env": [], "optional_env": []}
    cur_list: Optional[str] = None
    item: Optional[dict] = None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        line = raw.strip()
        if indent == 0:
            cur_list, item = None, None
            if ":" in line:
                k, v = line.split(":", 1)
                k = k.strip()
                if k in lists:
                    cur_list = k
                elif v.strip() and v.strip() not in (">", "|", ">-", "|-"):
                    top[k] = _scalar(v)
            continue
        if cur_list is None:
            continue
        if line.startswith("- "):
            body = line[2:].strip()
            if ":" in body:
                k, v = body.split(":", 1)
                item = {k.strip(): _scalar(v)}
                lists[cur_list].append(item)
            else:                       # "- NAME" short form
                item = {"name": _scalar(body)}
                lists[cur_list].append(item)
        elif item is not None and ":" in line:
            k, v = line.split(":", 1)
            item[k.strip()] = _scalar(v)
    if top.get("kind") and top.get("kind") != "platform":
        return None
    keep = ("_ALLOWED_USERS", "_HOME_CHANNEL", "_HOME_ADDRESS", "_IMAP_HOST", "_SMTP_PORT")

    def fld(e, req):
        return {"name": str(e.get("name", "")), "prompt": str(e.get("prompt") or e.get("description") or e.get("name", "")),
                "help": str(e.get("description") or ""), "secret": e.get("password") is True,
                "url": str(e.get("url") or ""), "required": req}
    fields = [fld(e, True) for e in lists["requires_env"] if e.get("name")]
    fields += [fld(e, False) for e in lists["optional_env"] if str(e.get("name", "")).endswith(keep)]
    return {"label": str(top.get("label") or ""), "fields": fields}


def _installed() -> Dict[str, dict]:
    found: Dict[str, dict] = {}
    for d in _hermes_plugin_dirs():
        for m in sorted(d.glob("*/plugin.yaml")):
            try:
                info = parse_manifest(m.read_text(encoding="utf-8"))
            except OSError:
                continue
            if info and info["fields"]:
                found[m.parent.name] = info
    return found


_CACHE: dict = {"at": 0.0, "value": None}


def catalog() -> List[dict]:
    """Every platform, best-known first. `source` says whether it came from your Hermes or Orrery's copy.
    Cached for a minute: the agent list asks for it on every refresh."""
    import time
    if _CACHE["value"] is not None and time.time() - _CACHE["at"] < 60:
        return _CACHE["value"]
    _CACHE.update(at=time.time(), value=_build())
    return _CACHE["value"]


def _build() -> List[dict]:
    merged: Dict[str, dict] = {k: dict(v, source="orrery") for k, v in CATALOG.items()}
    for k, v in _installed().items():
        merged[k] = dict(v, label=v["label"] or merged.get(k, {}).get("label") or k, source="hermes")
    order = [k for k in FIRST if k in merged] + sorted(k for k in merged if k not in FIRST)
    out = []
    for k in order:
        v = merged[k]
        out.append({"key": k, "label": v["label"] or k, "fields": v["fields"], "guide": GUIDES.get(k, []),
                    "status": STATUS_SUPPORT.get(k, ""), "verify": k in ("discord", "telegram"),
                    "source": v["source"]})
    return out


def get(key: str) -> Optional[dict]:
    return next((p for p in catalog() if p["key"] == key), None)


# ------------------------------------------------------------------ what an agent has
def connected(env: dict, plat: dict) -> dict:
    """Which of a platform's settings an agent has filled in. Names only, never values."""
    req = [f["name"] for f in plat["fields"] if f["required"]]
    have = [f["name"] for f in plat["fields"] if env.get(f["name"])]
    return {"key": plat["key"], "label": plat["label"], "configured": bool(req) and all(env.get(n) for n in req),
            "missing": [n for n in req if not env.get(n)], "filled": have}


def agent_platforms(home: Path) -> List[dict]:
    env = read_env(home / ".env")
    out = []
    for p in catalog():
        c = connected(env, p)
        if c["filled"]:
            out.append(c)
    return out


# ------------------------------------------------------------------ writing the agent's .env
_NAME = re.compile(r"^[A-Z][A-Z0-9_]{1,80}$")


def _quote(value: str) -> str:
    """Same quoting as Hermes' own save_env_value, so Hermes reads it back exactly."""
    if value == "":
        return value
    if not ("#" in value or '"' in value or "'" in value or any(c.isspace() for c in value)):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _defines(line: str, key: str) -> bool:
    s = line.strip()
    if s.startswith("export "):
        s = s[7:].lstrip()
    return s.split("=", 1)[0].strip() == key if "=" in s else False


def write_env(home: Path, values: Dict[str, str], allowed: Optional[set] = None) -> List[str]:
    """Set (or replace) keys in an agent's .env. Returns the key names written. Never logs values.

    Only keys a platform declares can be written (`allowed`), so this can't be used to change
    anything else in the file. The file stays readable by you only (0600)."""
    clean = {}
    for k, v in values.items():
        k = str(k).strip()
        v = str(v).replace("\r", "").replace("\n", "").strip() if v is not None else ""
        if not _NAME.match(k) or (allowed is not None and k not in allowed):
            raise ValueError(f"{k} isn't a setting of this platform")
        if v:
            clean[k] = v
    if not clean:
        return []
    path = home / ".env"
    home.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True) if path.exists() else []
    for k, v in clean.items():
        idx = next((i for i, l in enumerate(lines) if _defines(l, k)), None)
        row = f"{k}={_quote(v)}\n"
        if idx is None:
            if lines and not lines[-1].endswith("\n"):
                lines[-1] += "\n"
            lines.append(row)
        else:
            lines[idx] = row
    fd, tmp = tempfile.mkstemp(dir=str(home), prefix=".env.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.writelines(lines)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return sorted(clean)


def connect(home: Path, key: str, values: Dict[str, str], copy_from: Optional[Path] = None) -> List[str]:
    """Connect an agent to a platform. `copy_from` (another agent) fills in allowed users and home channel
    that were left blank, so you don't have to look them up twice."""
    plat = get(key)
    if not plat:
        raise ValueError("Hermes doesn't know that platform")
    allowed = {f["name"] for f in plat["fields"]}
    vals = {k: v for k, v in (values or {}).items() if str(v or "").strip()}
    if copy_from:
        other = read_env(copy_from / ".env")
        for f in plat["fields"]:
            if not f["required"] and not f["secret"] and f["name"] not in vals and other.get(f["name"]):
                vals[f["name"]] = other[f["name"]]
    have = read_env(home / ".env")
    missing = [f["prompt"] for f in plat["fields"] if f["required"] and not vals.get(f["name"]) and not have.get(f["name"])]
    if missing:
        raise ValueError("Still needed: " + ", ".join(missing))
    return write_env(home, vals, allowed)


# ------------------------------------------------------------------ checking a token before saving it
def _get_json(url: str, headers: Optional[dict] = None, timeout: float = 10) -> dict:
    from .util import use_bundled_certs
    use_bundled_certs()
    req = urllib.request.Request(url, headers={"User-Agent": "Orrery (https://github.com/apojidelegraphics/Orrery)", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https hosts only)
        return json.loads(r.read().decode("utf-8") or "{}")


def verify(key: str, values: Dict[str, str]) -> dict:
    """Ask the platform who this token belongs to. Only Discord and Telegram can be checked this way."""
    try:
        if key == "discord":
            tok = str(values.get("DISCORD_BOT_TOKEN") or "").strip()
            if not tok:
                return {"ok": False, "error": "Paste the bot token first"}
            me = _get_json("https://discord.com/api/v10/users/@me", {"Authorization": f"Bot {tok}"})
            bid = str(me.get("id") or "")
            name = me.get("global_name") or me.get("username") or "your bot"
            return {"ok": True, "name": name, "id": bid,
                    "invite": f"https://discord.com/oauth2/authorize?client_id={bid}&scope=bot+applications.commands&permissions={DISCORD_PERMISSIONS}" if bid else ""}
        if key == "telegram":
            tok = str(values.get("TELEGRAM_BOT_TOKEN") or "").strip()
            if not re.match(r"^\d+:[A-Za-z0-9_-]{20,}$", tok):
                return {"ok": False, "error": "That doesn't look like a BotFather token (it's numbers, a colon, then letters)"}
            me = _get_json(f"https://api.telegram.org/bot{tok}/getMe")
            if not me.get("ok"):
                return {"ok": False, "error": "Telegram didn't accept that token"}
            u = (me.get("result") or {}).get("username") or ""
            return {"ok": True, "name": (me.get("result") or {}).get("first_name") or u, "id": u,
                    "invite": f"https://t.me/{u}" if u else ""}
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            return {"ok": False, "error": "That token was refused. Copy it again (Discord: Reset Token)."}
        return {"ok": False, "error": f"The platform answered with an error ({e.code}). Try again in a minute."}
    except (urllib.error.URLError, OSError, ValueError):
        return {"ok": False, "error": "Couldn't reach the platform. Check your internet connection."}
    return {"ok": None, "error": "This platform can't be checked from Orrery. It's checked when your agents restart."}
