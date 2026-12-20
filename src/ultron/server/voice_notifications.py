"""Rank recent notices in memory after a single explicit voice confirmation."""

from __future__ import annotations

import asyncio
import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Any

from ultron.server import app_tracker, voice_modes, voice_numbers
from ultron.server.ultron_safety import _lock, db, looks_secret

_REQUEST = re.compile(
    r"what did i miss|(?:summari[sz]e|read|review) (?:my )?(?:recent )?"
    r"(?:(?P<windows>windows )?notifications|(?P<queued>queued reminders))"
    r"(?: page (?P<page>.+))?",
    re.I,
)
_PRIVATE = re.compile(
    r"\b(?:otp|passcode|password|verification|pin|sign.in|authentication|token)\b"
    r"|\b(?:2fa|mfa|one[\s\u2010\u2011-]?time|(?:security|login|log[\s-]in|access)"
    r"[\s-]*(?:code|key))\b"
    r"|\b\d(?:[\s\u2010-\u2013-]*\d){3,7}\b"
    r"|\b\d{4,8}\b|\S{28,}",
    re.I,
)
_NEGATED_URGENCY = re.compile(
    r"\b(?:not\s+|non[\s\u2010\u2011-]?)(?:urgent|overdue|critical|emergency)\b", re.I
)
_URGENT = re.compile(r"\b(?:urgent|overdue|emergency|critical|due now)\b", re.I)
_TIMED = re.compile(r"\b(?:missed call|meeting|deadline|appointment|reminder)\b", re.I)


@dataclass(frozen=True)
class Notice:
    title: str
    timestamp: float
    reminder: bool = False


_SOURCES = {
    "both": "Windows notification titles and queued KIM reminders",
    "windows": "Windows notification titles",
    "queued": "queued KIM reminders",
}


_COMMANDS = {
    "both": "read notifications",
    "windows": "read Windows notifications",
    "queued": "read queued reminders",
}
_PAGE_SIZE = 5


def requested(text: str) -> bool:
    return bool(_REQUEST.fullmatch(text))


def preview(text: str) -> str | dict[str, Any]:
    match = _REQUEST.fullmatch(text)
    if not match:
        return "Ask directly for a notification summary."
    scope = "windows" if match["windows"] else "queued" if match["queued"] else "both"
    page = voice_numbers.number(match["page"] or "1")
    if not page:
        return "Request a positive notification page number."
    position = f" on page {page} of the current ranking" if page > 1 else ""
    return {
        "confirm": (
            f"Read up to five {_SOURCES[scope]} from the last 24 hours"
            f"{position} aloud once? "
            "Others may hear them. Say yes or cancel."
        ),
        "action": "local_notifications",
        "args": {"scope": scope, "page": page},
    }


async def _windows() -> list[Notice] | None:
    from winrt.windows.ui.notifications import NotificationKinds
    from winrt.windows.ui.notifications.management import (
        UserNotificationListener,
        UserNotificationListenerAccessStatus,
    )

    listener = UserNotificationListener.current
    if listener.get_access_status() != UserNotificationListenerAccessStatus.ALLOWED:
        return None
    notifications = await asyncio.wait_for(
        listener.get_notifications_async(NotificationKinds.TOAST), timeout=4
    )
    if listener.get_access_status() != UserNotificationListenerAccessStatus.ALLOWED:
        return None
    items = []
    for notice in notifications:
        for binding in notice.notification.visual.bindings:
            elements = binding.get_text_elements()
            if elements:
                items.append(Notice(elements[0].text, notice.creation_time.timestamp()))
                break
    return items


def _read_windows() -> list[Notice] | None:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        try:
            return asyncio.run(_windows())
        except (
            ImportError,
            OSError,
            RuntimeError,
            AttributeError,
            TypeError,
            ValueError,
        ):
            return None
    return None


def _pending() -> list[Notice]:
    with _lock, db() as con:
        rows = con.execute(
            "SELECT r.text, n.ts FROM reminder_notices n "
            "JOIN reminders r ON n.reminder=r.id ORDER BY n.ts DESC"
        ).fetchall()
    return [Notice(text, stamp, True) for text, stamp in rows]


def summary(scope: str, session: str, page: int = 1) -> str:
    if (
        type(page) is not int
        or not 1 <= page <= 999_999_999_999
        or not isinstance(scope, str)
        or scope not in _SOURCES
        or not isinstance(session, str)
        or not session.strip()
    ):
        return "Request a new notification review."

    def allowed() -> bool:
        return (
            voice_modes.allows(session, "local_notifications")
            and (scope == "windows" or voice_modes.allows(session, "list_reminders"))
            and app_tracker.desktop_active()
        )

    if not allowed():
        return "Review unavailable. Check your mode and use an unlocked desktop."
    windows = _read_windows() if scope != "queued" else None
    if scope == "windows" and windows is None:
        return "Windows notifications unavailable. Check Windows notification access."
    if scope == "both" and not allowed():
        return "Review stopped. Access changed."
    items = list(windows or [])
    if scope != "windows":
        items.extend(_pending())
    source = "Reviewing " + _SOURCES[scope] + "."
    if scope == "both" and windows is None:
        source = "Windows notifications unavailable. Only queued KIM reminders checked."
    result = _ranked(items, source, scope, page)
    return result if allowed() else "Review stopped. Access changed."


def _ranked(items: list[Notice], source: str, scope: str, page: int) -> str:
    now = time.time()
    ranked = []
    hidden = 0
    for item in items:
        if not now - 86400 <= item.timestamp <= now:
            continue
        title = " ".join(item.title.split())
        if not title or len(title) > 120 or not title.isprintable():
            hidden += 1
            continue
        # Check both representations, but only ever read the original aloud.
        normalized = unicodedata.normalize("NFKC", title)
        if (
            _PRIVATE.search(title)
            or _PRIVATE.search(normalized)
            or looks_secret(title)
            or looks_secret(normalized)
        ):
            hidden += 1
            continue
        if _URGENT.search(_NEGATED_URGENCY.sub("", normalized)):
            priority = 0
        elif item.reminder or _TIMED.search(title):
            priority = 1
        else:
            priority = 2
        label = "Reminder" if item.reminder else "Windows title"
        ranked.append((priority, -item.timestamp, f"{label}: {title}"))
    ranked.sort()
    parts = [source, f"Last 24 hours: {len(ranked)} available, {hidden} hidden."]
    start = (page - 1) * _PAGE_SIZE
    end = start + _PAGE_SIZE
    if page > 1:
        if start >= len(ranked):
            return " ".join(
                [*parts, f"No items on page {page} in the current ranking."]
            )
        parts.append(f"Page {page}.")
    parts.extend(text for _, _, text in ranked[start:end])
    if len(ranked) > end:
        parts.append(
            f"{len(ranked) - end} more omitted. For a fresh ranking, "
            f"say {_COMMANDS[scope]} page {page + 1}."
        )
    return " ".join(parts)
