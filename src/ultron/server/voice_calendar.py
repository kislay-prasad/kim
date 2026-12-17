"""Local, approval-gated calendar. Times use the computer's local time zone."""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from typing import Any

from ultron.server.ultron_safety import _lock, db, looks_secret

_DAY = r"(today|tomorrow|\d{4}-\d\d-\d\d)"
_ADD = re.compile(
    r"(?:add|create|schedule) (?:an? )?(?:appointment|event) (.+?) (?:on )?"
    + _DAY
    + r" at (\d{1,2})(?::(\d\d))?\s*(am|pm)? for (\d{1,3}) minutes?",
    re.I,
)
_SHOW = re.compile(
    r"(?:list|read|show)(?: me)? (?:my )?(?:calendar|events|appointments)(?: (?:for )?"
    + _DAY
    + r")?",
    re.I,
)
_CANCEL = re.compile(r"cancel (?:appointment|event) (\d{1,12})", re.I)
_GUARD = re.compile(
    r"(?:(?:add|create|schedule|cancel) (?:an? )?(?:appointment|event)"
    r"|(?:list|read|show)(?: me)? (?:my )?(?:calendar|events|appointments))\b",
    re.I,
)
_HELP = "Try add appointment design review tomorrow at 3 pm for 30 minutes."


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def day(raw: str) -> date:
    if raw.casefold() in ("today", "tomorrow"):
        return date.today() + timedelta(days=int(raw.casefold() == "tomorrow"))
    return date.fromisoformat(raw)


def stamp(local: datetime) -> float:
    value = local.timestamp()
    if (
        datetime.fromtimestamp(value) != local
        or local.replace(fold=1).timestamp() != value
    ):
        raise ValueError("Ambiguous or missing local time")
    return value


def _when(start: float, end: float) -> str:
    first = datetime.fromtimestamp(start)
    return f"{first:%d %b %Y %H:%M} to {datetime.fromtimestamp(end):%H:%M}"


def agenda(target: date) -> list[str]:
    start = datetime.combine(target, datetime.min.time())
    with _lock, db() as con:
        rows = con.execute(
            "SELECT id,title,start,finish FROM appointments "
            "WHERE start<? AND finish>? ORDER BY start",
            (stamp(start + timedelta(days=1)), stamp(start)),
        ).fetchall()
    return [
        f"Appointment {number}, {title}, {_when(a, b)}." for number, title, a, b in rows
    ]


def prepare(text: str) -> str | dict[str, Any]:
    try:
        if match := _SHOW.fullmatch(text):
            rows = agenda(day(match[1] or "today"))
            return "Local calendar. " + (" ".join(rows) or "No appointments.")
        if match := _CANCEL.fullmatch(text):
            with _lock, db() as con:
                row = con.execute(
                    "SELECT id,title,start,finish FROM appointments WHERE id=?",
                    (int(match[1]),),
                ).fetchone()
            if not row:
                return "No matching local appointment."
            number, title, a, b = row
            question = f"Cancel local appointment {number}, {title}, {_when(a, b)}?"
            args = {"remove": row}
        elif match := _ADD.fullmatch(text):
            title, raw_day, hour, minute, period, length = match.groups()
            h, m, duration = int(hour), int(minute or 0), int(length)
            if not 1 <= duration <= 480 or len(title) > 100 or looks_secret(title):
                return _HELP
            if period:
                if not 1 <= h <= 12:
                    return _HELP
                h = h % 12 + (12 if period.lower() == "pm" else 0)
            start = datetime.combine(day(raw_day), datetime.min.time()).replace(
                hour=h, minute=m
            )
            end = start + timedelta(minutes=duration)
            a, b = stamp(start), stamp(end)
            if a <= time.time() or end.date() != start.date() or b - a != duration * 60:
                return "Choose a future time within one day without a clock change."
            question = f"Add {title}, {_when(a, b)} to your local calendar only?"
            args = {"title": title, "start": a, "finish": b, "when": _when(a, b)}
        else:
            return _HELP
    except (ValueError, OSError, OverflowError):
        return _HELP
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "local_calendar",
        "args": args,
    }


def execute(args: dict[str, Any]) -> str:
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")
        if "remove" in args:
            deleted = con.execute(
                "DELETE FROM appointments WHERE id=? AND title=? "
                "AND start=? AND finish=?",
                args["remove"],
            )
            return (
                "Appointment cancelled."
                if deleted.rowcount
                else "Appointment changed. Review it again."
            )
        a, b = args["start"], args["finish"]
        if a <= time.time() or _when(a, b) != args["when"]:
            return "The time changed. Review it again."
        if con.execute(
            "SELECT 1 FROM appointments WHERE start<? AND finish>?", (b, a)
        ).fetchone():
            return "Another local appointment overlaps. Nothing added."
        row = con.execute(
            "INSERT INTO appointments(title,start,finish) VALUES(?,?,?)",
            (args["title"], a, b),
        )
    return f"Added local appointment {row.lastrowid}. No invitations sent."
