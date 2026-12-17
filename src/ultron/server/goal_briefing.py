"""Local goals and on-demand spoken briefing using the assistant's SQLite store."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from ultron.server.ultron_safety import _lock, db, looks_secret

_CREATE = re.compile(r"(?:add|create|set) (?:a |my )?goal(?: to| called)? (.+)", re.I)
_UPDATE = re.compile(
    r"(?:set |update )?goal (\d{1,12}) "
    r"(progress|next step|milestone|title)(?: to)? (.+)",
    re.I,
)
_REMOVE = re.compile(r"(delete|complete) goal (\d{1,12})", re.I)
_SHOW = re.compile(
    r"(?:list|show|read)(?: me)? (?:my )?goals(?: page (\d{1,6}))?", re.I
)
_BRIEF = re.compile(
    r"(?:(?:give|read|tell) me )?(?:my |the )?morning brief(?:ing)?", re.I
)
_FOCUS = re.compile(
    r"what should i (?:work on|focus on)(?: next)?|suggest (?:a |my )?next task", re.I
)
_TOPIC = re.compile(r"i prefer working on (.{2,60})", re.I)
_DURATION = re.compile(r"i prefer (\d{1,3})[ -]minute focus sessions", re.I)
HELP = "Try add a goal to study Spanish. Then say set goal 1 next step to read."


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


def prepare(text: str) -> str | dict[str, Any]:
    if focus_request(text):
        return _suggest()
    if _BRIEF.fullmatch(text):
        return summary(True)
    if show := _SHOW.fullmatch(text):
        return summary(False, max(1, int(show[1] or 1)))
    if len(text) > 210 or looks_secret(text):
        return "Use a short goal without passwords, codes or keys."
    if (create := _CREATE.fullmatch(text)) and not re.match(r"set goal \d", text, re.I):
        args = {"title": create[1]}
        question = f"Add the goal {create[1]}?"
    elif match := _UPDATE.fullmatch(text) or _REMOVE.fullmatch(text):
        if match.re is _REMOVE:
            number = int(match[2])
            field, value = (
                ("progress", "100")
                if match[1].lower() == "complete"
                else ("delete", "")
            )
        else:
            number = int(match[1])
            field, value = match[2].lower(), match[3]
        if field == "progress":
            amount = re.fullmatch(r"(\d{1,3})(?: ?%| percent)?", value, re.I)
            if not amount or int(amount[1]) > 100:
                return "Use a percentage from zero to one hundred."
            value = amount[1]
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
