"""Local, approval-gated calendar. Times use the computer's local time zone."""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from typing import Any

from ultron.server import voice_numbers
from ultron.server.ultron_safety import _lock, db, looks_secret

_DAY = r"(today|tomorrow|\d{4}-\d\d-\d\d)"
_CLOCK = r"([a-z0-9:.\- ]{1,40})"
_LENGTH = r"([0-9]{1,3}|[a-z]+(?:[ -][a-z]+)?) minutes?"
_ADD = re.compile(
    r"(?:add|create|schedule) (?:an? )?(?:appointment|event) (.+?) (?:on )?"
    + _DAY
    + rf" at {_CLOCK} for {_LENGTH}",
    re.I,
)
_SHOW = re.compile(
    r"(?:list|read|show)(?: me)? (?:my )?(?:calendar|events|appointments)(?: (?:for )?"
    + _DAY
    + r")?",
    re.I,
)
_CANCEL = re.compile(
    r"cancel (?:appointment|event) (?:number )?([0-9]{1,12}|[a-z]+(?:[ -][a-z]+)?)",
    re.I,
)
_MOVE_PREFIX = r"(?:move|reschedule) (?:an? )?(?:appointment|event)\b"
_MOVE = re.compile(
    _MOVE_PREFIX
    + r" (?:number )?([0-9]{1,12}|[a-z]+(?:[ -][a-z]+)?) to "
    + _DAY
    + rf" at {_CLOCK}",
    re.I,
)
_MOVE_HELP = "Try reschedule appointment one to tomorrow at three PM."
_GUARD = re.compile(
    r"(?:(?:add|create|schedule|cancel|move|reschedule) (?:an? )?(?:appointment|event)"
    r"|(?:list|read|show)(?: me)? (?:my )?(?:calendar|events|appointments))\b",
    re.I,
)
_PROPOSE = re.compile(
    r"(?:find (?:free |available )?(?:meeting )?times|"
    r"draft (?:a |an )?(?:meeting|appointment) proposal)"
    r"(?: for)? " + _DAY + rf" for {_LENGTH}(?: between {_CLOCK} and {_CLOCK})?",
    re.I,
)
_GUEST = re.compile(
    r"[,.]? (?:and )?(?:they are|they['’]re|(?:the |another |a )?guest is) free from ",
    re.I,
)
_GUEST_WINDOW = re.compile(rf"{_CLOCK} to {_CLOCK}", re.I)
_GUEST_HELP = (
    "Give each guest one window in your local time, "
    "like they are free from ten AM to noon."
)
_PROPOSAL_GUARD = re.compile(
    r"(?:find (?:free |available )?(?:meeting )?times|"
    r"draft (?:a |an )?(?:meeting|appointment) proposal)\b",
    re.I,
)
_EXAMPLE = "Try draft a meeting proposal tomorrow for 30 minutes between 9 and 17."
_HELP = "Try add appointment design review tomorrow at 3 pm for 30 minutes."


def requested(text: str) -> bool:
    return bool(_GUARD.match(text) or _PROPOSAL_GUARD.match(text))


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


def agenda(target: date, *, brief_at: float | None = None) -> list[str]:
    """Keep the full day for calendar reads and only remaining items for briefs."""
    start = datetime.combine(target, datetime.min.time())
    finish = stamp(start + timedelta(days=1))
    since = stamp(start) if brief_at is None else brief_at
    # A fourth row is enough to indicate there are more appointments.
    limit = -1 if brief_at is None else 4
    with _lock, db() as con:
        rows = con.execute(
            "SELECT id,title,start,finish FROM appointments "
            "WHERE start<? AND finish>? ORDER BY start,id LIMIT ?",
            (finish, since, limit),
        ).fetchall()
    lines = []
    for number, title, a, b in rows:
        if brief_at is not None and len(lines) == 3:
            lines.append("For more appointments, say show calendar today.")
            break
        prefix = "In progress. " if brief_at is not None and a <= brief_at else ""
        lines.append(f"{prefix}Appointment {number}, {title}, {_when(a, b)}.")
    return lines


def _proposal(text: str) -> str:
    request, *guests = _GUEST.split(text)
    match = _PROPOSE.fullmatch(request)
    if not match:
        return _EXAMPLE
    raw, length, first_clock, last_clock = match.groups()
    target = day(raw)
    minutes = voice_numbers.number(length)
    start_time = voice_numbers.clock(first_clock or "09:00")
    end_time = voice_numbers.clock(last_clock or "17:00")
    if minutes is None or start_time is None or end_time is None:
        return _EXAMPLE
    midnight = datetime.combine(target, datetime.min.time())
    first = midnight.replace(hour=start_time[0], minute=start_time[1])
    last = midnight.replace(hour=end_time[0], minute=end_time[1])
    if not 5 <= minutes <= 240 or first >= last or target < date.today():
        return _EXAMPLE
    if stamp(last) - stamp(first) != (last - first).total_seconds():
        return "Choose a window without a clock change."
    # Every supplied window is a separate constraint, never an alternative.
    for guest in guests:
        window = _GUEST_WINDOW.fullmatch(guest)
        if not window:
            return _GUEST_HELP
        lower = voice_numbers.clock(window[1])
        upper = voice_numbers.clock(window[2])
        if lower is None or upper is None or lower >= upper:
            return _GUEST_HELP
        left = midnight.replace(hour=lower[0], minute=lower[1])
        right = midnight.replace(hour=upper[0], minute=upper[1])
        try:
            elapsed = stamp(right) - stamp(left)
        except (ValueError, OSError, OverflowError):
            return "Choose a guest window without a clock change."
        if elapsed != (right - left).total_seconds():
            return "Choose a guest window without a clock change."
        first, last = max(first, left), min(last, right)
    if first >= last:
        return "No shared window in the local times you gave. Nothing reserved or sent."
    start, end = stamp(first), stamp(last)
    with _lock, db() as con:
        busy = con.execute(
            "SELECT start,finish FROM appointments "
            "WHERE start<? AND finish>? ORDER BY start",
            (end, start),
        ).fetchall()
    now = time.time()
    cursor = first
    duration = timedelta(minutes=minutes)
    options = []
    while cursor + duration <= last and len(options) < 3:
        a, b = stamp(cursor), stamp(cursor + duration)
        if a > now and all(b <= booked or a >= finish for booked, finish in busy):
            options.append(f"{cursor:%H:%M}–{cursor + duration:%H:%M}")
            cursor += duration
        else:
            cursor += timedelta(minutes=5)
    note = (
        f"Checked only KIM’s local calendar for {target:%d %b %Y}, "
        f"{first:%H:%M} to {last:%H:%M}, at five-minute intervals."
    )
    if guests:
        note += (
            f" Applied {len(guests)} guest availability "
            f"{'window' if len(guests) == 1 else 'windows'} you gave in local time. "
            "No guest calendars checked."
        )
    if not options:
        return note + " No suitable openings found."
    times = ", ".join(options)
    zone = first.astimezone().strftime("UTC%z")
    return (
        f"{note} Unsent draft: Would any of these times on {target:%d %b %Y} "
        f"work for you? {times} ({zone}). Nothing reserved or sent."
    )


_MOVE_CONFLICT = "SELECT 1 FROM appointments WHERE id<>? AND start<? AND finish>?"
_BUSY = "Another local appointment overlaps. Nothing moved."


def _move_preview(
    row: tuple[int, str, float, float], raw_day: str, clock: str
) -> str | dict[str, Any]:
    number, title, old_start, old_end = row
    parsed = voice_numbers.clock(clock)
    if parsed is None:
        return _MOVE_HELP
    try:
        start = datetime.combine(day(raw_day), datetime.min.time()).replace(
            hour=parsed[0], minute=parsed[1]
        )
        end = start + timedelta(seconds=old_end - old_start)
        a, b = stamp(start), stamp(end)
    except (ValueError, OSError, OverflowError):
        return _MOVE_HELP
    if min(a, old_start) <= time.time():
        return "Both the original and new appointment must be in the future."
    if start.date() != end.date() or b - a != old_end - old_start:
        return "Choose a time within one day without a clock change."
    if a == old_start:
        return "That appointment is already at that time."
    with _lock, db() as con:
        if con.execute(_MOVE_CONFLICT, (number, b, a)).fetchone():
            return _BUSY
    before, after = _when(old_start, old_end), _when(a, b)
    return {
        "confirm": (
            f"Move local appointment {number}, {title}, from {before} to {after}? "
            "No invitations will be sent. Say yes or cancel."
        ),
        "action": "local_calendar",
        "args": {"move": row, "before": before, "start": a, "finish": b, "when": after},
    }


def prepare(text: str) -> str | dict[str, Any]:
    try:
        if _PROPOSAL_GUARD.match(text):
            try:
                return _proposal(text)
            except (ValueError, OverflowError, OSError):
                return _EXAMPLE
        if match := _SHOW.fullmatch(text):
            rows = agenda(day(match[1] or "today"))
            return "Local calendar. " + (" ".join(rows) or "No appointments.")
        move = _MOVE.fullmatch(text)
        if not move and re.match(_MOVE_PREFIX, text, re.I):
            return _MOVE_HELP
        if match := move or _CANCEL.fullmatch(text):
            appointment = voice_numbers.number(match[1])
            if not appointment:
                if move:
                    return _MOVE_HELP
                return "Say cancel appointment followed by its number."
            with _lock, db() as con:
                row = con.execute(
                    "SELECT id,title,start,finish FROM appointments WHERE id=?",
                    (appointment,),
                ).fetchone()
            if not row:
                return "No matching local appointment."
            number, title, a, b = row
            if move:
                return _move_preview(row, move[2], move[3])
            question = f"Cancel local appointment {number}, {title}, {_when(a, b)}?"
            args = {"remove": row}
        elif match := _ADD.fullmatch(text):
            title, raw_day, clock, length = match.groups()
            parsed = voice_numbers.clock(clock)
            duration = voice_numbers.number(length)
            if (
                parsed is None
                or duration is None
                or not 1 <= duration <= 480
                or len(title) > 100
                or looks_secret(title)
            ):
                return _HELP
            h, m = parsed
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
        if "move" in args:
            number, title, old_start, old_end = args["move"]
            if (
                old_start <= time.time()
                or _when(old_start, old_end) != args["before"]
                or b - a != old_end - old_start
            ):
                return "The time changed. Review it again."
            if con.execute(_MOVE_CONFLICT, (number, b, a)).fetchone():
                return _BUSY
            updated = con.execute(
                "UPDATE appointments SET start=?,finish=? "
                "WHERE id=? AND title=? AND start=? AND finish=?",
                (a, b, number, title, old_start, old_end),
            )
            if not updated.rowcount:
                return "Appointment changed. Review it again."
            return (
                f"Moved local appointment {number} to {_when(a, b)}. "
                "No invitations sent."
            )
        if con.execute(
            "SELECT 1 FROM appointments WHERE start<? AND finish>?", (b, a)
        ).fetchone():
            return "Another local appointment overlaps. Nothing added."
        row = con.execute(
            "INSERT INTO appointments(title,start,finish) VALUES(?,?,?)",
            (args["title"], a, b),
        )
    return f"Added local appointment {row.lastrowid}. No invitations sent."
