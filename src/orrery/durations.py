"""Turn '30m', '2h', '1h30m', 'tonight', '18:30', 'tomorrow' into an end time."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Optional

TONIGHT_HOUR = 22


def parse_until(text: Optional[str], now: Optional[datetime] = None) -> Optional[datetime]:
    """None/''/'forever' -> no end. Raises ValueError on nonsense."""
    now = now or datetime.now()
    if text is None:
        return None
    t = text.strip().lower()
    if t in ("", "forever", "never", "none"):
        return None
    if t in ("tonight", "until tonight"):
        end = now.replace(hour=TONIGHT_HOUR, minute=0, second=0, microsecond=0)
        return end if end > now else end + timedelta(days=1)
    if t in ("tomorrow", "until tomorrow"):
        return (now + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
    m = re.fullmatch(r"(?:until\s+)?(\d{1,2}):(\d{2})\s*(am|pm)?", t)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        end = now.replace(hour=h, minute=mi, second=0, microsecond=0)
        return end if end > now else end + timedelta(days=1)
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*(d|h|m|min|mins|minutes|hr|hrs|hours?)", t)
    if parts and re.fullmatch(r"(?:\s*\d+(?:\.\d+)?\s*(?:d|h|m|min|mins|minutes|hr|hrs|hours?)\s*)+", t):
        secs = 0.0
        for n, u in parts:
            n = float(n)
            secs += n * (86400 if u == "d" else 3600 if u.startswith("h") else 60)
        return now + timedelta(seconds=secs)
    if t.isdigit():  # bare number = minutes
        return now + timedelta(minutes=int(t))
    raise ValueError(f"can't read duration '{text}' (try 30m, 2h, tonight or 18:30)")


def human_left(end: Optional[datetime], now: Optional[datetime] = None) -> str:
    if end is None:
        return "no end"
    now = now or datetime.now()
    s = int((end - now).total_seconds())
    if s <= 0:
        return "expired"
    h, m = divmod(s // 60, 60)
    return f"{h}h {m:02d}m" if h else f"{max(m, 1)}m"
