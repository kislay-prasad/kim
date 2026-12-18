"""Local wall-clock reminders. One missed notification per series after restart."""

from __future__ import annotations

import re
import secrets
import time
from datetime import datetime, timedelta
from typing import Any

from ultron.server import voice_numbers
from ultron.server.ultron_safety import _lock, db, looks_secret

_DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_REPEAT = re.compile(
    r"remind me (?:every (day|weekday|monday|tuesday|"
    r"wednesday|thursday|friday|saturday|sunday)|"
    r"(daily|weekdays)) at (.{1,40}?) to (.+)",
    re.I,
)
_ONCE = re.compile(r"remind me (today|tomorrow) at (.{1,40}?) to (.+)", re.I)
_DIGITAL = re.compile(r"([0-9]{1,2})(?::([0-9]{2}))?", re.I)
_PERIOD = re.compile(r"([ap])\.?m\.?$", re.I)
_CANCEL = re.compile(
    r"(?:cancel|remove|delete) (?:my )?reminder(?: number)? "
    r"([0-9]{1,15}|[a-z]+(?:[ -][a-z]+)?)",
    re.I,
)
EXAMPLE = "Try remind me every Monday at 9 AM to review my goals."


def matches(text: str) -> bool:
    return bool(
        re.match(r"remind me (?:every|daily|weekdays|today|tomorrow)\b", text, re.I)
    )


def next_time(now: datetime, pattern: str, hour: int, minute: int) -> datetime:
    """Keep the requested wall time across DST. Skip nonexistent local times."""
    for offset in range(15):
        day = now.date() + timedelta(days=offset)
        if pattern == "weekday" and day.weekday() > 4:
            continue
        if pattern not in {"day", "weekday"} and pattern != _DAYS[day.weekday()]:
            continue
        candidate = now.replace(
            year=day.year,
            month=day.month,
            day=day.day,
            hour=hour,
            minute=minute,
            second=0,
            microsecond=0,
            fold=0,
        )
        restored = datetime.fromtimestamp(candidate.timestamp(), tz=now.tzinfo)
        if restored == candidate and candidate.timestamp() > now.timestamp():
            return candidate
    raise ValueError("No matching local time")


def _clock(value: str) -> tuple[int, int] | None:
    text = value.lower().strip()
    if text in {"noon", "midnight"}:
        return (12 if text == "noon" else 0), 0
    period = _PERIOD.search(text)
    if period:
        text = text[: period.start()].rstrip()
    if digital := _DIGITAL.fullmatch(text):
        h, m = int(digital[1]), int(digital[2] or 0)
    else:
        # Spoken twelve-hour times need an explicit period.
        if not period:
            return None
        hour, _, minute = text.partition(" ")
        h = voice_numbers.number(hour)
        m = voice_numbers.number(minute.removeprefix("oh ")) if minute else 0
        if h is None or m is None or (minute.startswith("oh ") and m > 9):
            return None
    if h > 23 or m > 59 or (period and not 1 <= h <= 12):
        return None
    if period:
        h = h % 12 + (12 if period[1] == "p" else 0)
    return h, m


def preview(text: str) -> str | dict[str, Any]:
    once = _ONCE.fullmatch(text)
    match = once or _REPEAT.fullmatch(text)
    if not match:
        if re.match(r"remind me (?:today|tomorrow)\b", text, re.I):
            return "Try remind me tomorrow at nine AM to review my goals."
        return EXAMPLE
    clock, task = match.groups()[-2:]
    parsed = _clock(clock)
    if not parsed:
        return "Use a time like nine fifteen AM or 18:30."
    h, m = parsed
    if len(task) > 200 or looks_secret(task):
        return "Use a short reminder without passwords, codes or keys."
    if once:
        from ultron.server.voice_calendar import stamp

        now = datetime.now()
        due = (now + timedelta(days=int(once[1].lower() == "tomorrow"))).replace(
            hour=h, minute=m, second=0, microsecond=0, fold=0
        )
        try:
            timestamp = stamp(due)
        except ValueError:
            return "That time is missing or ambiguous locally. Choose another time."
        if timestamp <= now.timestamp():
            return "That time has passed. Choose a future time."
        return {
            "confirm": (
                f"On {due:%d %b %Y %H:%M} local time, remind you once to {task}? "
                "Say yes or cancel."
            ),
            "action": "set_reminder",
            "args": {"text": task, "due": timestamp},
        }
    day, adverb = match.groups()[:2]
    pattern = (
        day.lower() if day else ("day" if adverb.lower() == "daily" else "weekday")
    )
    due = next_time(datetime.now(), pattern, h, m)
    return {
        "confirm": (
            f"Every {pattern} at {h:02}:{m:02}, starting {due:%d %b}, "
            f"remind you to {task}? Say yes or cancel."
        ),
        "action": "set_reminder",
        "args": {"text": task, "due": due.timestamp(), "schedule": (pattern, h, m)},
    }


def cancel_preview(text: str) -> str | dict[str, Any]:
    match = _CANCEL.fullmatch(text)
    if not match:
        return "Say list reminders, then cancel reminder followed by its number."
    number = int(match[1]) if match[1].isdigit() else voice_numbers.number(match[1])
    if not number:
        return "Choose one reminder number from the list."
    with _lock, db() as con:
        row = con.execute(
            "SELECT r.text,r.due,s.pattern FROM reminders r "
            "LEFT JOIN reminder_schedule s "
            "ON r.id=s.reminder WHERE r.id=? AND done=0",
            (number,),
        ).fetchone()
    if not row:
        return "No matching reminder."
    task, due, pattern = row
    scope = f" and all future repeats every {pattern}" if pattern else ""
    return {
        "confirm": (
            f"Cancel reminder {number}, {task}, due "
            f"{datetime.fromtimestamp(due):%d %b %H:%M}{scope}? Say yes or cancel."
        ),
        "action": "cancel_reminder",
        "args": {"id": number, "text": task, "due": due},
    }


def cancel(args: dict[str, Any]) -> str:
    with _lock, db() as con:
        result = con.execute(
            "UPDATE reminders SET done=1 WHERE id=? AND text=? AND due=? AND done=0",
            (args["id"], args["text"], args["due"]),
        )
        if not result.rowcount:
            return "That reminder changed or already fired. Please review it again."
        con.execute("DELETE FROM reminder_schedule WHERE reminder=?", (args["id"],))
    return "Reminder cancelled."


def collect_due(now: datetime) -> None:
    """Advance the schedule and enqueue the local notice in the same transaction."""
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")
        rows = con.execute(
            "SELECT r.id,r.text,s.pattern,s.hour,s.minute FROM reminders r "
            "LEFT JOIN reminder_schedule s ON r.id=s.reminder "
            "WHERE r.done=0 AND r.due<=? ORDER BY r.due",
            (now.timestamp(),),
        ).fetchall()
        for number, task, pattern, hour, minute in rows:
            if pattern:
                due = next_time(now, pattern, hour, minute)
                con.execute(
                    "UPDATE reminders SET due=? WHERE id=?", (due.timestamp(), number)
                )
            else:
                con.execute("UPDATE reminders SET done=1 WHERE id=?", (number,))
            con.execute(
                "INSERT INTO reminder_notices(reminder,ts) VALUES (?,?)",
                (number, now.timestamp()),
            )


_LEASE_SECONDS = 60


def claim_notices() -> list[dict[str, Any]]:
    """Reserve one queued reminder for a local client until it confirms receipt."""
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")
        now = time.time()
        # A backward wall-clock adjustment must not strand a lease for hours.
        con.execute(
            "DELETE FROM reminder_receipts WHERE expires<=? OR expires>?",
            (now, now + _LEASE_SECONDS),
        )
        row = con.execute(
            "SELECT n.id,r.text,n.ts FROM reminder_notices n JOIN reminders r "
            "ON n.reminder=r.id WHERE NOT EXISTS (SELECT 1 FROM reminder_receipts) "
            "ORDER BY n.id LIMIT 1"
        ).fetchone()
        if not row:
            return []
        receipt = secrets.token_hex(24)
        con.execute(
            "INSERT INTO reminder_receipts(notice,receipt,expires) VALUES (?,?,?)",
            (row[0], receipt, now + _LEASE_SECONDS),
        )
        return [
            {
                "kind": "reminder",
                "text": f"Reminder: {row[1]}",
                "ts": row[2],
                "receipt": receipt,
            }
        ]


def acknowledge(receipt: str) -> bool:
    with _lock, db() as con:
        now = time.time()
        return bool(
            con.execute(
                "DELETE FROM reminder_notices WHERE id IN ("
                "SELECT notice FROM reminder_receipts WHERE receipt=? "
                "AND expires>? AND expires<=?)",
                (receipt, now, now + _LEASE_SECONDS),
            ).rowcount
        )


def take_notices() -> list[dict[str, Any]]:
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")
        rows = con.execute(
            "SELECT n.id,r.text,n.ts FROM reminder_notices n JOIN reminders r "
            "ON n.reminder=r.id WHERE n.id NOT IN "
            "(SELECT notice FROM reminder_receipts) "
            "ORDER BY n.id LIMIT 50"
        ).fetchall()
        con.executemany(
            "DELETE FROM reminder_notices WHERE id=?", [(row[0],) for row in rows]
        )
    return [
        {"kind": "reminder", "text": f"Reminder: {task}", "ts": stamp}
        for _, task, stamp in rows
    ]
