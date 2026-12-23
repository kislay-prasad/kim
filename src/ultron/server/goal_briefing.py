"""Local goals and on-demand spoken briefing using the assistant's SQLite store."""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from ultron.server import voice_numbers
from ultron.server.ultron_safety import _lock, db, looks_secret
from ultron.server.voice_numbers import number as _number

_ID = r"(?:number )?([0-9]{1,12}|[a-z]+(?:[ -][a-z]+)?)"
_CREATE = re.compile(r"(?:add|create|set) (?:a |my )?goal(?: to| called)? (.+)", re.I)
_FIELDS = "progress|next step|milestone|title|due date|deadline"
_UPDATE = re.compile(
    r"(?:(?:set|update) )?(?:my )?goal " + _ID + rf" ({_FIELDS})(?: to)? (.+)",
    re.I,
)
_REMOVE = re.compile(r"(delete|complete) (?:my )?goal " + _ID, re.I)
_SHOW = re.compile(
    r"(?:list|show|read)(?: me)? (?:my )?goals(?: page (.{1,32}))?", re.I
)
_ACTIVE = re.compile(r"(?:list|show|read)(?: me)? (?:my )?active goals(?: (.*))?", re.I)
_BRIEF = re.compile(
    r"(?:(?:give|read|tell) me |read )?(?:my |the )?morning brief(?:ing)?", re.I
)
_NOTICE = re.compile(
    r"(what time is|set|schedule|disable|turn off) (?:my |the )?"
    r"morning brief(?:ing)?(?: notice)?(?: (?:to|at|for) (.*))?",
    re.I,
)
_FOCUS = re.compile(
    r"what should i (?:work on|focus on)(?: next)?|suggest (?:a |my )?next task", re.I
)
_TOPIC = re.compile(r"i prefer working on (.{2,60})", re.I)
_DURATION = re.compile(
    r"i prefer ([0-9]{1,3}|[a-z]+(?:[ -][a-z]+)?)[ -]minute focus sessions", re.I
)
HELP = "Try add a goal to study Spanish. Then say set goal 1 next step to read."


_WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_MONTHS = (
    "january february march april may june july august september october "
    "november december"
).split()
_DAY_MONTH = re.compile(
    r"(?:(\d{1,2})(?:st|nd|rd|th)? (?:of )?([a-z]+)|([a-z]+) (\d{1,2})(?:st|nd|rd|th)?)"
    r"(?:,? (\d{4}))?"
)


def _today() -> date:
    return date.today()


def parse_due(spoken: str) -> date | None:
    """Read a spoken or typed date. Unclear input is rejected, never guessed."""
    text = spoken.strip().rstrip(".!?").lower()
    today = _today()
    if text in {"today", "tomorrow"}:
        return today + timedelta(days=int(text == "tomorrow"))
    weekday = text.removeprefix("next ")
    if weekday in _WEEKDAYS:
        # A weekday always means the next one, never today.
        ahead = (_WEEKDAYS.index(weekday) - today.weekday() - 1) % 7 + 1
        return today + timedelta(days=ahead)
    try:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
            return date.fromisoformat(text)
        if not (match := _DAY_MONTH.fullmatch(text)):
            return None
        number = int(match[1] or match[4])
        month = _MONTHS.index(match[2] or match[3]) + 1
        if match[5]:
            return date(int(match[5]), month, number)
        found = date(today.year, month, number)
        return found if found >= today else date(today.year + 1, month, number)
    except ValueError:
        return None


def _due_line(due: str) -> str:
    day = date.fromisoformat(due)
    gap = (day - _today()).days
    if gap < 0:
        return f"Overdue since {day:%A} {day.day} {day:%B}."
    if gap < 2:
        return f"Due {'tomorrow' if gap else 'today'}."
    return f"Due {day:%A} {day.day} {day:%B}."


# Dated goals come first, earliest first. Undated goals keep their ID order.
_URGENCY = "COALESCE(d.due,'9999-99-99'), g.id"
_GOALS = "FROM goals g LEFT JOIN goal_due d ON d.goal_id=g.id"


def _numbered_update(text: str) -> bool:
    # Reserve numbered edits, including malformed ones, before matching creation.
    start = re.match(r"set (?:a |my )?goal (\S+)", text, re.I)
    if not start:
        return False
    first = start[1].lower().split("-", 1)[0]
    if first in {"called", "to"}:
        return False
    return (
        _number(first) is not None
        or first in {"number", "minus", "negative"}
        or bool(re.match(r"[+#-]?\d", start[1]))
        or bool(
            re.search(
                r" (?:progress|next step|milestone|title|due date|deadline)\b",
                text,
                re.I,
            )
        )
    )


def focus_request(text: str) -> bool:
    return bool(_FOCUS.fullmatch(text))


def _suggest() -> str:
    """Apply explicit preferences to active goals without creating a second profile."""
    with _lock, db() as con:
        goals = con.execute(
            f"SELECT g.id,g.title,g.next_step,d.due {_GOALS} "
            f"WHERE g.progress<100 ORDER BY {_URGENCY}"
        ).fetchall()
        facts = con.execute(
            "SELECT id,fact FROM memory WHERE fact LIKE 'I prefer %' "
            "ORDER BY ts DESC,id DESC"
        ).fetchall()
    if not goals:
        return "No active goals. Try add a goal to learn Spanish."
    topic = duration = None
    for number, fact in facts:
        if looks_secret(fact):
            continue
        if topic is None and (match := _TOPIC.fullmatch(fact)):
            topic = (number, match[1].casefold())
        if duration is None and (match := _DURATION.fullmatch(fact)):
            minutes = _number(match[1])
            if minutes is not None and 5 <= minutes <= 120:
                duration = (number, minutes)
        if topic and duration:
            break
    eligible = goals
    reasons = []
    if topic:
        pattern = re.compile(r"(?<!\w)" + re.escape(topic[1]) + r"(?!\w)")
        matches = [
            row
            for row in goals
            if pattern.search(f"{row[1]} {row[2] or ''}".casefold())
        ]
        if matches:
            eligible = matches
            reasons.append(f"Topic matched memory {topic[0]}.")
        else:
            reasons.append(f"No active goal matched the topic in memory {topic[0]}.")
    # A deadline outranks having a next step written down.
    first = eligible[0]
    number, title, step, due = (
        first if first[3] else next((row for row in eligible if row[2]), first)
    )
    action = step or "choose the first step"
    suggestion = f"Goal {number}, {title}. Try this: {action}."
    if due:
        suggestion += f" {_due_line(due)}"
    if duration:
        reasons.append(f"Try {duration[1]} minutes, based on memory {duration[0]}.")
    if not reasons:
        reasons.append("I used your active goal list. No focus preferences applied.")
    return " ".join([suggestion, *reasons])


def brief_request(text: str) -> bool:
    return bool(_BRIEF.fullmatch(text))


def matches(text: str) -> bool:
    return bool(
        brief_request(text)
        or _NOTICE.fullmatch(text)
        or _SHOW.fullmatch(text)
        or _ACTIVE.fullmatch(text)
        or re.match(
            r"(?:(?:add|create|set|delete|complete|update) (?:a |my )?)?goal\b",
            text,
            re.I,
        )
    )


def summary(brief: bool, page: int = 1, *, active_after: int | None = None) -> str:
    # The goal last heard is the boundary, so earlier changes don't shift it.
    active = brief or active_after is not None
    limit = 3 if active else 5
    with _lock, db() as con:
        columns = "g.id,g.title,g.progress,g.milestone,g.next_step,d.due"
        if active:
            where, key = "g.progress<100", []
            if active_after:
                cursor = con.execute(
                    f"SELECT COALESCE(d.due,'9999-99-99') {_GOALS} WHERE g.id=?",
                    (active_after,),
                ).fetchone()
                if cursor is None and con.execute("SELECT 1 FROM goal_due").fetchone():
                    # Its place in the urgency order is unknown once deleted.
                    return "That goal is gone. Say list active goals to start again."
                where += f" AND ({_URGENCY}) > (?, ?)"
                key = [cursor[0] if cursor else "9999-99-99", active_after]
            rows = con.execute(
                f"SELECT {columns} {_GOALS} WHERE {where} ORDER BY {_URGENCY} LIMIT ?",
                (*key, limit + 1),
            ).fetchall()
        else:
            rows = con.execute(
                f"SELECT {columns} {_GOALS} ORDER BY g.id LIMIT ? OFFSET ?",
                (limit + 1, (page - 1) * limit),
            ).fetchall()
        reminders = (
            con.execute(
                "SELECT id,due,text FROM reminders WHERE done=0 ORDER BY due,id LIMIT 4"
            ).fetchall()
            if brief
            else []
        )
    lines = []
    if brief:
        from ultron.server import voice_calendar, voice_projects

        now = datetime.now()
        lines.append(f"Today is {now:%A, %d %B}.")
        lines.extend(voice_calendar.agenda(now.date(), brief_at=now.timestamp()))
        lines.extend(voice_projects.briefing())
        lines.extend(
            f"Reminder {number}, "
            f"{datetime.fromtimestamp(due):%a %d %b at %H:%M}, {task}."
            for number, due, task in reminders[:3]
        )
        if len(reminders) > 3:
            lines.append(
                f"For more, say list reminders after reminder {reminders[2][0]}."
            )
        if not reminders:
            lines.append("No upcoming reminders.")
    for number, title, progress, milestone, step, due in rows[:limit]:
        lines.append(f"Goal {number}, {title}, {progress} percent complete.")
        if due and progress < 100:
            lines.append(_due_line(due))
        if milestone and not active:
            lines.append(f"Milestone, {milestone}.")
        if step and progress < 100:
            lines.append(f"Next step, {step}.")
    if not rows:
        if active_after:
            lines.append(f"No more active goals after goal {active_after}.")
        else:
            lines.append("No active goals." if active else "No goals on this page.")
    elif active and len(rows) > limit:
        lines.append(
            f"For more, say read active goals after goal {rows[limit - 1][0]}."
        )
    elif len(rows) > limit:
        lines.append(f"Say list goals page {page + 1} for more.")
    return " ".join(lines)


def notice_settings(con: sqlite3.Connection) -> dict[str, str]:
    values = dict(
        con.execute(
            "SELECT k,v FROM kv WHERE k IN "
            "('brief_at','brief_revision','brief_from','brief_sent')"
        )
    )
    values.setdefault("brief_at", os.environ.get("ULTRON_BRIEF_TIME", ""))
    values.setdefault("brief_revision", "0")
    if not re.fullmatch(r"(?:0[0-9]|1[01]):[0-5][0-9]", values["brief_at"]):
        values["brief_at"] = ""
    return values


def _morning_time(value: str) -> str | None:
    parsed = voice_numbers.clock(value)
    if parsed is None:
        # Morning implies AM for one through eleven. Twelve needs an explicit AM.
        hour = _number(value.lower().partition(" ")[0])
        if hour is None or not 1 <= hour <= 11:
            return None
        parsed = voice_numbers.clock(value + " AM")
    if parsed is None or parsed[0] >= 12:
        return None
    return f"{parsed[0]:02}:{parsed[1]:02}"


def _notice_request(match: re.Match[str]) -> str | dict[str, Any]:
    command, value = match.groups()
    help_text = "Choose a morning time, for example set my morning brief to 7:30 AM."
    with _lock, db() as con:
        current = notice_settings(con)
    if command.lower() == "what time is" and value is None:
        at = current["brief_at"]
        return (
            f"Morning brief notice at {at} local time."
            if at
            else "Morning brief notices are off."
        )
    if command.lower() in {"disable", "turn off"} and value is None:
        at = ""
        question = "Turn off daily morning brief notices?"
    elif command.lower() in {"set", "schedule"}:
        if not (at := _morning_time(value or "")):
            return help_text
        question = (
            f"Set the daily morning brief notice for {at} local time? "
            "I will only announce that the brief is ready, before noon "
            "and after recent input on an unlocked desktop."
        )
    else:
        return help_text
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "local_goals",
        "args": {"brief_at": at, "revision": current["brief_revision"]},
    }


def change_notice(args: dict[str, Any], now: datetime, events) -> str:
    """Reschedule under the same lock used for enqueueing and draining notices."""
    at = args["brief_at"]
    with _lock:
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            current = notice_settings(con)
            if current["brief_revision"] != args["revision"]:
                return "The morning brief schedule changed. Please review it again."
            tomorrow = (
                at < now.strftime("%H:%M")
                or current.get("brief_sent") == now.date().isoformat()
            )
            start = now.date() + timedelta(days=int(tomorrow))
            con.executemany(
                "INSERT OR REPLACE INTO kv(k,v) VALUES (?,?)",
                [
                    ("brief_at", at),
                    ("brief_from", start.isoformat()),
                    ("brief_revision", str(int(args["revision"]) + 1)),
                ],
            )
        for event in list(events):
            if event["kind"] == "brief":
                events.remove(event)
    if not at:
        return "Morning brief notices are off."
    first = "tomorrow" if tomorrow else "today"
    return f"Morning brief notice set for {at} local time, starting {first}."


def prepare(text: str) -> str | dict[str, Any]:
    if notice := _NOTICE.fullmatch(text):
        return _notice_request(notice)
    if focus_request(text):
        return _suggest()
    if brief_request(text):
        return summary(True)
    if active := _ACTIVE.fullmatch(text):
        if active[1] is None:
            return summary(False, active_after=0)
        cursor = re.fullmatch(r"after goal " + _ID, active[1], re.I)
        after = _number(cursor[1]) if cursor else None
        if not after:
            return "Use a positive goal number. Try read active goals after goal three."
        return summary(False, active_after=after)
    if show := _SHOW.fullmatch(text):
        page = _number(show[1] or "1")
        if not page or page > 999999:
            return "Choose a goal page from 1 to 999999."
        return summary(False, page)
    if len(text) > 210 or looks_secret(text):
        return "Use a short goal without passwords, codes or keys."
    if (create := _CREATE.fullmatch(text)) and not _numbered_update(text):
        args = {"title": create[1]}
        question = f"Add the goal {create[1]}?"
    elif match := _UPDATE.fullmatch(text) or _REMOVE.fullmatch(text):
        if match.re is _REMOVE:
            number = _number(match[2])
            field, value = (
                ("progress", "100")
                if match[1].lower() == "complete"
                else ("delete", "")
            )
        else:
            number = _number(match[1])
            field, value = match[2].lower(), match[3]
        if not number or value.lower() == "to":
            return HELP
        if field == "progress":
            raw = re.sub(r"(?: ?%| percent)$", "", value, flags=re.I)
            amount = _number(raw)
            if amount is None or amount > 100 or (raw.isdigit() and len(raw) > 3):
                return "Use a percentage from zero to one hundred."
            value = str(amount)
        said = value
        if field in {"due date", "deadline"}:
            field = "due date"
            if value.rstrip(".!?").lower() in {"none", "nothing", "clear", "never"}:
                value, said = "", "nothing"
            elif day := parse_due(value):
                value, said = day.isoformat(), f"{day:%A} {day.day} {day:%B %Y}"
            else:
                return "Say a date, such as Friday, tomorrow or 5 January."
        with _lock, db() as con:
            row = con.execute(
                "SELECT title,revision FROM goals WHERE id=?", (number,)
            ).fetchone()
        if not row:
            return "I couldn't find that goal."
        args = {"number": number, "revision": row[1], "field": field, "value": value}
        question = (
            f"Delete goal {number}, {row[0]}?"
            if field == "delete"
            else f"Set {field} for goal {number}, {row[0]}, to {said}?"
        )
    else:
        return HELP
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "local_goals",
        "args": args,
    }


def execute(args: dict[str, Any]) -> str:
    with _lock, db() as con:
        if "title" in args:
            row = con.execute("INSERT INTO goals(title) VALUES (?)", (args["title"],))
            return f"Added goal {row.lastrowid}."
        key = args["number"], args["revision"]
        field = args["field"]
        if field == "due date":
            result = con.execute(
                "UPDATE goals SET revision=revision+1 WHERE id=? AND revision=?", key
            )
            if result.rowcount and args["value"]:
                con.execute(
                    "INSERT OR REPLACE INTO goal_due VALUES (?,?)",
                    (args["number"], args["value"]),
                )
            elif result.rowcount:
                con.execute("DELETE FROM goal_due WHERE goal_id=?", (args["number"],))
        elif field == "delete":
            result = con.execute("DELETE FROM goals WHERE id=? AND revision=?", key)
        else:
            result = con.execute(
                "UPDATE goals SET revision=revision+1, "
                "title=CASE WHEN ?='title' THEN ? ELSE title END, "
                "progress=CASE WHEN ?='progress' THEN ? ELSE progress END, "
                "milestone=CASE WHEN ?='milestone' THEN ? ELSE milestone END, "
                "next_step=CASE WHEN ?='next step' THEN ? ELSE next_step END "
                "WHERE id=? AND revision=?",
                (field, args["value"]) * 4 + key,
            )
        if not result.rowcount:
            return "That goal changed. Review it again."
    return "Goal deleted." if field == "delete" else "Goal updated."
