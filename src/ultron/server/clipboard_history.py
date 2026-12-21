"""Session-only, opt-in clipboard entries. No passive capture or disk storage."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from ultron.server.ultron_safety import desktop_control_disabled


@dataclass(frozen=True)
class Entry:
    text: str = field(repr=False)
    category: str
    expires: float
    saved_at: float
    timeout: threading.Timer = field(repr=False)
    identity: object = field(default_factory=object, repr=False)

    def expired(self, now: float) -> bool:
        # Some monotonic clocks pause across suspend. A wall-clock rollback
        # must not extend the lifetime of private content either.
        return now >= self.expires or not 0 <= time.time() - self.saved_at < 600


_lock = threading.Lock()
_entries: dict[str, list[Entry]] = {}


def _drop(session: str, now: float) -> list[Entry]:
    kept = []
    for item in _entries.pop(session, []):
        if item.expired(now):
            item.timeout.cancel()
        else:
            kept.append(item)
    if kept:
        _entries[session] = kept
    return kept


def clear(session: str) -> None:
    with _lock:
        _drop(session, float("inf"))


def _expire(session: str) -> None:
    with _lock:
        _drop(session, time.monotonic())


def save(session: str, text: str, category: str, stop: threading.Event) -> str:
    if store(session, text, category, stop):
        return "Saved in this conversation for ten minutes."
    if stop.is_set() or desktop_control_disabled():
        return "Stopped. Nothing saved."
    return "Clipboard history is full. Clear saved entries or wait for expiry."


def store(session: str, text: str, category: str, stop: threading.Event) -> bool:
    with _lock:
        now = time.monotonic()
        items = _drop(session, now)
        if stop.is_set() or desktop_control_disabled():
            return False
        if len(items) >= 10 or (not items and len(_entries) >= 8):
            return False
        timer = threading.Timer(600, _expire, args=(session,))
        timer.daemon = True
        timer.start()
        items.append(Entry(text, category, now + 600, time.time(), timer))
        _entries[session] = items
        return True


def select(
    session: str, query: str, before: bool, stop: threading.Event
) -> Entry | None:
    with _lock:
        if stop.is_set() or desktop_control_disabled():
            return None
        items = _drop(session, time.monotonic())
        matches = [
            i
            for i, item in enumerate(items)
            if (query == item.category if before else query in item.text.casefold())
        ]
        if len(matches) != 1 or (before and matches[0] == 0):
            return None
        return items[matches[0] - int(before)]


def recall(session: str, query: str, before: bool, stop: threading.Event) -> str | None:
    item = select(session, query, before, stop)
    return item.text if item else None
