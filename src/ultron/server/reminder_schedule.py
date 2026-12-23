"""Local wall-clock reminders. One missed notification per series after restart."""

from __future__ import annotations

import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta
from typing import Any

from ultron.server import app_tracker, voice_numbers
from ultron.server.ultron_safety import _lock, db, looks_secret

DELIVERY = (
    "Delivery waits for recent input on an unlocked desktop. "
    "Reminders at least ten minutes late are shown silently. Say yes or cancel."
)
_DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_REPEAT = re.compile(
    r"remind me (?:every (day|weekday|monday|tuesday|"
    r"wednesday|thursday|friday|saturday|sunday)|"
    r"(daily|weekdays)) at (.{1,40}?) to (.+)",
    re.I,
)
_ONCE = re.compile(r"remind me (today|tomorrow) at (.{1,40}?) to (.+)", re.I)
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


def _once(
    day: str, h: int, m: int, task: str, *, goal: tuple[int, int] | None = None
) -> str | dict[str, Any]:
    from ultron.server.voice_calendar import stamp

    now = datetime.now()
    due = (now + timedelta(days=int(day.lower() == "tomorrow"))).replace(
        hour=h, minute=m, second=0, microsecond=0, fold=0
    )
    try:
        timestamp = stamp(due)
    except ValueError:
        return "That time is missing or ambiguous locally. Choose another time."
    if timestamp <= now.timestamp():
        return "That time has passed. Choose a future time."
    args: dict[str, Any] = {"text": task, "due": timestamp}
    when = f"{due:%d %b %Y %H:%M} local time"
    if goal is None:
        question = f"On {when}, remind you once to {task}?"
    else:
        args["goal"] = goal
        question = (
            f"Save a one-time reminder for {when}? {task}. "
            "This copy stays even if you change or delete the goal."
        )
    return {
        "confirm": question + " " + DELIVERY,
        "action": "set_reminder",
        "args": args,
    }


_GOAL_PREFIX = r"remind me about (?:the |my )?next step"
_GOAL = re.compile(
    _GOAL_PREFIX + r" (?:for|of) (?:my )?goal (?:number )?(.{1,32}?) "
    r"(today|tomorrow) at (.{1,40})",
    re.I,
)


def goal_requested(text: str) -> bool:
    return bool(re.match(_GOAL_PREFIX + r"\b", text, re.I))


def goal_step(con: sqlite3.Connection, number: int) -> tuple[int, str] | None:
    row = con.execute(
        "SELECT revision,next_step FROM goals WHERE id=? AND progress<100", (number,)
    ).fetchone()
    if not row or not row[1] or not row[1].strip():
        return None
    task = f"Goal {number}, {row[1]}"
    if len(task) > 200 or looks_secret(task):
        return None
    return row[0], task


def goal_preview(text: str) -> str | dict[str, Any]:
    match = _GOAL.fullmatch(text)
    number = voice_numbers.number(match[1]) if match else None
    clock = voice_numbers.clock(match[3]) if match else None
    if not match or not number or not clock:
        return "Try remind me about the next step for goal one tomorrow at nine AM."
    with _lock, db() as con:
        current = goal_step(con, number)
    if not current:
        return "Choose an active goal with a short, non-sensitive next step."
    revision, task = current
    return _once(match[2], *clock, task, goal=(number, revision))


def preview(text: str) -> str | dict[str, Any]:
    once = _ONCE.fullmatch(text)
    match = once or _REPEAT.fullmatch(text)
    if not match:
        if re.match(r"remind me (?:today|tomorrow)\b", text, re.I):
            return "Try remind me tomorrow at nine AM to review my goals."
        return EXAMPLE
    clock, task = match.groups()[-2:]
    parsed = voice_numbers.clock(clock)
    if not parsed:
        return "Use a time like nine fifteen AM or 18:30."
    h, m = parsed
    if len(task) > 200 or looks_secret(task):
        return "Use a short reminder without passwords, codes or keys."
    if once:
        return _once(once[1], h, m, task)
    day, adverb = match.groups()[:2]
    pattern = (
        day.lower() if day else ("day" if adverb.lower() == "daily" else "weekday")
    )
    due = next_time(datetime.now(), pattern, h, m)
    return {
        "confirm": (
            f"Every {pattern} at {h:02}:{m:02}, starting {due:%d %b}, "
            f"remind you to {task}? {DELIVERY}"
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
            "SELECT r.id,r.due,s.pattern,s.hour,s.minute FROM reminders r "
            "LEFT JOIN reminder_schedule s ON r.id=s.reminder "
            "WHERE r.done=0 AND r.due<=? ORDER BY r.due",
            (now.timestamp(),),
        ).fetchall()
        for number, scheduled, pattern, hour, minute in rows:
            if pattern:
                due = next_time(now, pattern, hour, minute)
                con.execute(
                    "UPDATE reminders SET due=? WHERE id=?", (due.timestamp(), number)
                )
            else:
                con.execute("UPDATE reminders SET done=1 WHERE id=?", (number,))
            con.execute(
                "INSERT INTO reminder_notices(reminder,ts) VALUES (?,?)",
                (number, scheduled),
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
        # Leave the notice unleased while locked, idle or unable to check.
        # A timer or alarm must ring even if nobody has touched the PC.
        if not row or not (
            row[1].startswith(("Timer:", "Alarm:")) or app_tracker.desktop_active()
        ):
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
        if not rows or not app_tracker.desktop_active():
            return []
        con.executemany(
            "DELETE FROM reminder_notices WHERE id=?", [(row[0],) for row in rows]
        )
    return [
        {"kind": "reminder", "text": f"Reminder: {task}", "ts": stamp}
        for _, task, stamp in rows
    ]
