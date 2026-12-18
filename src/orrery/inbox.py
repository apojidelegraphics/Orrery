"""Discord (and Telegram) inbox: the latest conversations people had with any of your bots, in one list,
newest first, with whether the bot answered. Read from each profile's state.db (a copy, never the live file).

Reply sends a message as that agent's bot with `hermes send` (the same as the agent posting it), and
Hand off turns a message into a handoff card for another agent."""
from __future__ import annotations

import json
import re
import time
from typing import List

from .agents import discover, find
from .info import hermes_cmd
from .sqlsnap import snapshot

PLATFORMS = ("discord", "telegram", "slack", "signal", "whatsapp")


def _text(v) -> str:
    if v is None:
        return ""
    s = str(v)
    if s.startswith("[") or s.startswith("{"):
        try:
            j = json.loads(s)
            parts = j if isinstance(j, list) else [j]
            s = " ".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)) or s
        except ValueError:
            pass
    s = re.sub(r"<[^>]{0,80}>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def conversations(hours: int = 72, limit: int = 60) -> List[dict]:
    since = time.time() - hours * 3600
    out = []
    for a in discover():
        with snapshot(a.home / "state.db") as con:
            if con is None:
                continue
            try:
                cols = {r[1] for r in con.execute("PRAGMA table_info(sessions)")}
                if "source" not in cols:
                    continue
                q = ("SELECT id, source, chat_id, chat_type, thread_id, display_name, COALESCE(last_activity_at, started_at) AS t "
                     f"FROM sessions WHERE source IN ({','.join('?' * len(PLATFORMS))}) AND COALESCE(last_activity_at, started_at) >= ? "
                     "ORDER BY t DESC LIMIT 40")
                for sid, src, chat, ctype, thread, dname, t in con.execute(q, (*PLATFORMS, since)):
                    msgs = con.execute("SELECT role, content, timestamp FROM messages WHERE session_id = ? AND role IN ('user','assistant') "
                                       "AND content IS NOT NULL AND content != '' ORDER BY id DESC LIMIT 6", (sid,)).fetchall()
                    if not msgs:
                        continue
                    last_user = next((m for m in msgs if m[0] == "user"), None)
                    if not last_user:
                        continue
                    answered = msgs[0][0] == "assistant"
                    reply = next((m for m in msgs if m[0] == "assistant"), None)
                    out.append({"agent": a.name, "title": a.title, "session": sid, "platform": src,
                                "where": dname or f"{src} {ctype or ''}".strip(), "chat_id": str(chat or ""), "thread_id": str(thread or ""),
                                "message": _text(last_user[1])[:600], "at": float(last_user[2] or t or 0),
                                "answered": answered, "reply": _text(reply[1])[:300] if reply else None})
            except Exception:  # noqa: BLE001
                continue
    out.sort(key=lambda x: -x["at"])
    return out[:limit]


def reply(agent: str, platform: str, chat_id: str, thread_id: str, text: str) -> str:
    a = find(agent)
    if not a:
        raise ValueError("no such agent")
    text = str(text or "").strip()
    if not text:
        raise ValueError("Type a reply first")
    if platform not in PLATFORMS or not re.fullmatch(r"-?[0-9A-Za-z_]{1,40}", chat_id or ""):
        raise ValueError("Can't reply there")
    target = f"{platform}:{chat_id}" + (f":{thread_id}" if thread_id and re.fullmatch(r"[0-9A-Za-z_]{1,40}", thread_id) else "")
    ok, msg = hermes_cmd(a, "send", "--to", target, text[:1900], timeout=60)
    if not ok:
        raise ValueError(f"Not sent: {msg}")
    return "sent"


def hand_off(from_agent: str, to_agent: str, message: str, where: str = "", note: str = "") -> str:
    from .info import handoffs_dir
    d = handoffs_dir()
    a, b = find(from_agent), find(to_agent)
    if not d or not b:
        raise ValueError("Set up handoffs first (Settings → handoffs folder)" if not d else "no such agent")
    d.mkdir(parents=True, exist_ok=True)
    name = f"H-{time.strftime('%Y%m%d-%H%M%S')}-lucas-to-{b.name}.md"
    body = (f"---\ntype: handoff\nfrom: lucas\nto: {b.name}\nstatus: open\nrequested_by: lucas\ncreated: {time.strftime('%Y-%m-%d %H:%M')}\n"
            f"source: orrery-inbox\n---\n## Task\nSomeone wrote to {a.title if a else from_agent} in {where or 'chat'}. Please handle it."
            + (f"\n\n**Lucas says:** {note.strip()[:1000]}" if note and note.strip() else "")
            + f"\n\n**The message:** {str(message)[:1500]}\n\n## Result\n(to be filled in by the receiving agent)\n")
    (d / name).write_text(body, encoding="utf-8")
    return name[:-3]
