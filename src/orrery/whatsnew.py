"""What's new: the notes for each release, shown once after an update (a popup in the desktop app, the phone app and the
terminal app). The newest release comes first. Kept here (not read from CHANGELOG.md) so an installed copy has them too."""
from __future__ import annotations

import json
from typing import List, Optional

from . import __version__
from .paths import orrery_home

RELEASES: List[dict] = [
    {"version": "1.1.2", "date": "2026-12-18", "title": "Working means the same everywhere, and phone sign-out",
     "items": [
         "An agent counts as working in the app the same way as on the display board and Discord: busy now, or active in the "
         "last few minutes. Working agents get a WORKING tag in the list.",
         "Your Nexus usage on the phone: the app and the background service no longer sign each other out, and if Nexus "
         "can't be reached it shows the last numbers with a note instead of \"Sign in\".",
         "Phone app → Settings → This phone: which computer it's connected to, who's signed in to Nexus there, and Sign out of this phone.",
         "Steadier: one chat message at a time per agent, phone requests give up instead of hanging, and refreshes no longer pile up.",
         "New screenshots on the Orrery website.",
     ]},
    {"version": "1.1.1", "date": "2026-12-18", "title": "Steadier, and fixes from the screenshots",
     "items": [
         "Phone setup finds this computer's Tailscale address even when Tailscale's command hangs: Orrery asks Tailscale's own DNS, "
         "and remembers the address once it's found.",
         "A routine whose result was handed to the gateway says \"done\" once it's more than 6 hours old.",
         "\"Add a new agent\": the little planet stays on its ring.",
         "On a phone the Ask Orrery bar sits above the orbit, the same width as the cards, and no longer covers the ring names.",
         "Steadier: one bad request no longer stops the phone connection, a broken file no longer stops statuses syncing, "
         "and the terminal app keeps running if a refresh fails.",
     ]},
    {"version": "1.1.0", "date": "2026-12-18", "title": "The terminal app catches up, and What's new",
     "items": [
         "The terminal app (`orrery`) gets Chat: talk to any agent, or Ask Orrery about your setup, right in the terminal.",
         "Also new in the terminal: Memory (search the shared facts, mark one Wrong or Outdated, see the ones that may disagree), "
         "Inbox (what people said to your bots, reply as the bot), Snapshots (take, compare, restore), Away mode (press a), "
         "changing an agent's model (o on the Agents tab), health scores, today's budget and routine chains.",
         "This popup: after an update, Orrery shows what changed, once, in the app, on the phone and in the terminal. "
         "Settings → About and `orrery whatsnew` show it again any time.",
     ]},
    {"version": "1.0.1", "date": "2026-12-18", "title": "Fixes from the screenshots",
     "items": [
         "The display board's orbit looks like the app's: every agent on its own ring, the sun's rays, YOU and stars.",
         "Display board settings: a small QR code, and a readable Open the board button.",
         "Memory: the may-disagree list stays open; on a phone facts use the whole width.",
         "Phone fixes on System and Agents; delivery_queued shows as done in the terminal.",
     ]},
    {"version": "1.0.0", "date": "2026-12-18", "title": "Orrery 1.0",
     "items": [
         "The company board is a web page with the orbit (Settings → Display board).",
         "Ask Orrery lives in Chat, with an Ask pill on the System page.",
         "Change any agent's model from its card or side panel.",
     ]},
]


def _seen_path(surface: str):
    return orrery_home() / f"whatsnew-{surface}.json"


def notes(since: Optional[str] = None) -> List[dict]:
    """Releases newer than `since` (all of them when since is empty), newest first."""
    def key(v: str):
        return tuple(int(x) for x in str(v).split(".") if x.isdigit())
    return [r for r in RELEASES if not since or key(r["version"]) > key(since)]


def pending(surface: str = "tui") -> List[dict]:
    """What this surface hasn't shown yet. A first install shows only the current release."""
    p = _seen_path(surface)
    try:
        seen = json.loads(p.read_text(encoding="utf-8")).get("version")
    except Exception:  # noqa: BLE001
        seen = None
    if seen == __version__:
        return []
    out = notes(seen) if seen else [r for r in RELEASES if r["version"] == __version__]
    return out[:3]


def mark_seen(surface: str = "tui") -> None:
    p = _seen_path(surface)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": __version__}), encoding="utf-8")


def as_dict(surface: Optional[str] = None) -> dict:
    return {"version": __version__, "releases": RELEASES[:8], **({"pending": pending(surface)} if surface else {})}
