"""Local goals and on-demand spoken briefing using the assistant's SQLite store."""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from ultron.server.ultron_safety import _lock, db, looks_secret

_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_SPOKEN = {name: i for i, name in enumerate(_SMALL)}
for _value, _name in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
):
    _SPOKEN[_name] = _value * 10
    for _unit in range(1, 10):
        _SPOKEN[f"{_name} {_SMALL[_unit]}"] = _value * 10 + _unit
_SPOKEN["one hundred"] = 100


_ID = r"(?:number )?([0-9]{1,12}|[a-z]+(?:[ -][a-z]+)?)"
_CREATE = re.compile(r"(?:add|create|set) (?:a |my )?goal(?: to| called)? (.+)", re.I)
_UPDATE = re.compile(
    r"(?:(?:set|update) )?(?:my )?goal "
    + _ID
    + r" (progress|next step|milestone|title)(?: to)? (.+)",
    re.I,
)
_REMOVE = re.compile(r"(delete|complete) (?:my )?goal " + _ID, re.I)
_SHOW = re.compile(
    r"(?:list|show|read)(?: me)? (?:my )?goals(?: page (.{1,32}))?", re.I
)
_BRIEF = re.compile(
    r"(?:(?:give|read|tell) me |read )?(?:my |the )?morning brief(?:ing)?", re.I
)
_NOTICE = re.compile(
    r"(what time is|set|schedule|disable|turn off) (?:my |the )?"
    r"morning brief(?:ing)?(?: notice)?(?: (?:to|at) (.*))?",
    re.I,
)
_MORNING = re.compile(r"([01]?[0-9])(?::([0-5][0-9]))?(?: *a\.?m\.?)?", re.I)
_FOCUS = re.compile(
    r"what should i (?:work on|focus on)(?: next)?|suggest (?:a |my )?next task", re.I
)
_TOPIC = re.compile(r"i prefer working on (.{2,60})", re.I)
_DURATION = re.compile(r"i prefer (\d{1,3})[ -]minute focus sessions", re.I)
HELP = "Try add a goal to study Spanish. Then say set goal 1 next step to read."


def _number(text: str) -> int | None:
    if re.fullmatch(r"[0-9]{1,12}", text):
        return int(text)
    return _SPOKEN.get(text.lower().replace("-", " "))


def _numbered_update(text: str) -> bool:
    # Reserve numbered edits, including malformed ones, before matching creation.
    start = re.match(r"set (?:a |my )?goal (\S+)", text, re.I)
    if not start:
        return False
    first = start[1].lower().split("-", 1)[0]
    if first in {"called", "to"}:
        return False
    return (
        first in _SPOKEN
        or first in {"number", "minus", "negative"}
        or bool(re.match(r"[+#-]?\d", start[1]))
        or bool(re.search(r" (?:progress|next step|milestone|title)\b", text, re.I))
    )


def focus_request(text: str) -> bool:
    return bool(_FOCUS.fullmatch(text))


def _suggest() -> str:
    """Apply explicit preferences to active goals without creating a second profile."""
    with _lock, db() as con:
        goals = con.execute(
            "SELECT id,title,next_step FROM goals WHERE progress<100 ORDER BY id"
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
            if 5 <= int(match[1]) <= 120:
                duration = (number, int(match[1]))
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
    number, title, step = next((row for row in eligible if row[2]), eligible[0])
    action = step or "choose the first step"
    suggestion = f"Goal {number}, {title}. Try this: {action}."
    if duration:
        reasons.append(f"Try {duration[1]} minutes, based on memory {duration[0]}.")
    if not reasons:
        reasons.append("I used your active goal list. No focus preferences applied.")
    return " ".join([suggestion, *reasons])


def matches(text: str) -> bool:
    return bool(
        _BRIEF.fullmatch(text)
        or _NOTICE.fullmatch(text)
        or _SHOW.fullmatch(text)
        or re.match(
            r"(?:(?:add|create|set|delete|complete|update) (?:a |my )?)?goal\b",
            text,
            re.I,
        )
    )


def summary(brief: bool, page: int = 1) -> str:
    with _lock, db() as con:
        rows = con.execute(
            "SELECT id,title,progress,milestone,next_step FROM goals "
            "WHERE progress<100 OR ? ORDER BY id LIMIT ? OFFSET ?",
            (not brief, 3 if brief else 6, (page - 1) * 5),
        ).fetchall()
        reminders = (
            con.execute(
                "SELECT due,text FROM reminders WHERE done=0 ORDER BY due LIMIT 3"
            ).fetchall()
            if brief
            else []
        )
    lines = []
    if brief:
        from ultron.server import voice_calendar, voice_projects

        lines.append(f"Today is {datetime.now():%A, %d %B}.")
        lines.extend(voice_calendar.agenda(datetime.now().date())[:3])
        for project in voice_projects.snapshots()[:2]:
            info = project["details"]
            if info.get("task"):
                lines.append(f"{project['name']}. Next task, {info['task']}.")
            if info.get("deadline"):
                lines.append(f"{project['name']} is due {info['deadline']}.")
        lines.extend(
            f"{datetime.fromtimestamp(due):%a %d %b at %H:%M}, {task}."
            for due, task in reminders
        )
        if not reminders:
            lines.append("No upcoming reminders.")
    for number, title, progress, milestone, step in rows[:5]:
        lines.append(f"Goal {number}, {title}, {progress} percent complete.")
        if milestone and not brief:
            lines.append(f"Milestone, {milestone}.")
        if step and progress < 100:
            lines.append(f"Next step, {step}.")
    if not rows:
        lines.append("No active goals." if brief else "No goals on this page.")
    if len(rows) > 5:
        lines.append(f"Say list goals page {page + 1} for more.")
    return " ".join(lines)


def notice_settings(con: sqlite3.Connection) -> dict[str, str]:
    values = dict(
        con.execute(
            "SELECT k,v FROM kv WHERE k IN "
            "('brief_at','brief_revision','brief_from','brief_sent')"
        )
    )
    values.setdefault("brief_at", os.environ.get("ULTRON_BRIEF_TIME", "08:00"))
    values.setdefault("brief_revision", "0")
    if not re.fullmatch(r"(?:0[0-9]|1[01]):[0-5][0-9]", values["brief_at"]):
        values["brief_at"] = ""
    return values


def _morning_time(value: str) -> str | None:
    spoken = re.sub(r" *a\.?m\.?$", "", value.lower()).strip()
    hours = "one two three four five six seven eight nine ten eleven".split()
    minutes = {"": "00", "fifteen": "15", "thirty": "30", "forty five": "45"}
    hour, _, minute = spoken.partition(" ")
    if hour in hours and minute in minutes:
        return f"{hours.index(hour) + 1:02}:{minutes[minute]}"
    match = _MORNING.fullmatch(value)
    if not match or int(match[1]) >= 12:
        return None
    return f"{int(match[1]):02}:{match[2] or '00'}"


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
            "I will only announce that the brief is ready."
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
    if _BRIEF.fullmatch(text):
        return summary(True)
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
            else f"Set {field} for goal {number}, {row[0]}, to {value}?"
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
        if field == "delete":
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
