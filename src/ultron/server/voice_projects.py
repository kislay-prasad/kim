"""User-maintained project snapshots in the assistant's local database."""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from ultron.server import voice_numbers
from ultron.server.ultron_safety import _lock, db, looks_secret

_ID = r"(?:number )?([0-9]{1,12}|[a-z]{1,9}(?:[ -][a-z]{1,9})??)"
_PREVIEW = re.compile(r"preview (?:a |the )?(?:task )?handoff for project " + _ID, re.I)
_DEVICE = re.compile(
    r"(?:(?:pair|unpair|connect|disconnect|revoke) "
    r"(?:(?:my|a|the|another|this|paired|new|second) )*"
    r"(?:devices?|computers?|laptops?|phones?|pcs?)\b|"
    r"(?:list|show|check) (?:my )?(?:paired|linked) devices?\b|"
    r"(?:is |enable |disable |check |start |stop )?cross[- ]device\b|"
    r"(?:sync|transfer|send|continue|resume|move|hand off) "
    r"(?:(?:this|my|the|a|current|last) )*(?:conversation|chat|task|project)\b"
    r".*\b(?:device|computer|laptop|phone|pc|desktop)\b|"
    r"(?:preview |start |send |approve |accept )?(?:a |the )?(?:task )?handoff\b)",
    re.I,
)


def device_request(text: str) -> str | None:
    """Keep device requests local until pairing and transport are available."""
    if _PREVIEW.fullmatch(text):
        return None
    if _DEVICE.match(text):
        return (
            "Device pairing and sync are disabled. Nothing was sent. "
            "For a local preview, say preview handoff for project 1."
        )
    return None


_CREATE = re.compile(r"(?:add|create|start) (?:a )?project (?:called )?(.+)", re.I)
_LIST = re.compile(
    r"(?:list|show|read)(?: me)? (?:my )?projects(?: page (.{1,32}))?", re.I
)
_UPDATES = re.compile(
    r"(?:list|show|read)(?: me)? (?:my )?project updates(?: (.*))?", re.I
)
_BEFORE = re.compile(r"before project " + _ID, re.I)
_PAGE_SIZE = 8
_ITEM = re.compile(r"(show|read|delete) project " + _ID, re.I)
_FIELD = r"(objective|decision|milestone|deadline|blocker|task)"
_CLEAR = re.compile(r"clear project " + _ID + " " + _FIELD, re.I)
_UPDATE = re.compile(
    r"(?:set|update) project " + _ID + " " + _FIELD + r" (?:to )?(.+)",
    re.I,
)
_HELP = "Try create project Atlas, then set project 1 objective to finish the design."


def matches(text: str) -> bool:
    return bool(
        _UPDATES.fullmatch(text)
        or _PREVIEW.fullmatch(text)
        or re.match(r"(?:list|show|read)(?: me)? (?:my )?projects\b", text, re.I)
        or re.match(
            r"(?:(?:add|create|start|show|read|delete|set|update|clear) "
            r"(?:a )?)?project\b",
            text,
            re.I,
        )
    )


def snapshots() -> list[dict[str, Any]]:
    with _lock, db() as con:
        rows = con.execute(
            "SELECT id,name,details FROM projects ORDER BY id DESC"
        ).fetchall()
    return [
        {"id": i, "name": name, "details": json.loads(data)} for i, name, data in rows
    ]


def briefing(before: int | None = None) -> list[str]:
    """Read two actionable projects, keeping a stable boundary across edits."""
    lines = []
    last = None
    count = 0
    with _lock, db() as con:
        rows = con.execute(
            "SELECT id,name,details FROM projects "
            "WHERE (? IS NULL OR id < ?) ORDER BY id DESC",
            (before, before),
        )
        for number, name, raw in rows:
            info = json.loads(raw)
            task, deadline = info.get("task"), info.get("deadline")
            if not task and not deadline:
                continue
            if count == 2:
                lines.append(
                    f"For more, say read project updates before project {last}."
                )
                break
            title = f"Project {number}, {name}"
            if task:
                lines.append(f"{title}. Next task, {task}.")
            if deadline:
                lines.append(f"{name if task else title} is due {deadline}.")
            count += 1
            last = number
    return lines


def _preview(question: str, **args: Any) -> dict[str, Any]:
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "local_projects",
        "args": args,
    }


def prepare(text: str) -> str | dict[str, Any]:
    if updates := _UPDATES.fullmatch(text):
        if updates[1] is None:
            return " ".join(briefing()) or "No project updates with tasks or deadlines."
        match = _BEFORE.fullmatch(updates[1])
        before = voice_numbers.number(match[1]) if match else None
        if not before:
            return "Try read project updates before project 3."
        return " ".join(briefing(before)) or "No more project updates."
    if listing := _LIST.fullmatch(text):
        page = voice_numbers.number(listing[1] or "1")
        if not page or page > 999999:
            return "Choose a project page from 1 to 999999."
        with _lock, db() as con:
            rows = con.execute(
                "SELECT id,name FROM projects ORDER BY id DESC LIMIT ? OFFSET ?",
                (_PAGE_SIZE + 1, (page - 1) * _PAGE_SIZE),
            ).fetchall()
        if not rows:
            return (
                "You have no saved projects."
                if page == 1
                else "No projects on this page."
            )
        lines = [f"Project {number}, {name}" for number, name in rows[:_PAGE_SIZE]]
        if len(rows) > _PAGE_SIZE:
            lines.append(f"Say list projects page {page + 1}")
        return ". ".join(lines)
    if len(text) > 240 or looks_secret(text):
        return "Keep project entries short and leave out passwords, codes and keys."
    if create := _CREATE.fullmatch(text):
        name = create[1].strip()
        if not name or len(name) > 72:
            return "Use a project name up to 72 characters."
        return _preview(f"Create local project {name}?", name=name)
    if handoff := _PREVIEW.fullmatch(text):
        number = voice_numbers.number(handoff[1])
        if not number:
            return "Choose one project number for a local preview."
        with _lock, db() as con:
            row = con.execute(
                "SELECT revision FROM projects WHERE id=?", (number,)
            ).fetchone()
        if not row:
            return "No project with that number. Say list projects."
        return _preview(
            f"Read project {number}'s name, task and deadline aloud on this PC? "
            "Others may hear it. No device will receive it.",
            number=number,
            revision=row[0],
            handoff=True,
        )
    item = _ITEM.fullmatch(text)
    update = _UPDATE.fullmatch(text) or _CLEAR.fullmatch(text)
    if not item and not update:
        return _HELP
    number = voice_numbers.number(item[2] if item else update[1])
    if not number:
        return "Choose one project number. Say list projects."
    with _lock, db() as con:
        row = con.execute(
            "SELECT name,details,revision FROM projects WHERE id=?", (number,)
        ).fetchone()
    if not row:
        return "No project with that number. Say list projects."
    name, raw, revision = row
    details = json.loads(raw)
    title = f"Project {number}, {name}"
    if item:
        if item[1].lower() == "delete":
            return _preview(
                f"Delete {title} and all its saved details?",
                number=number,
                revision=revision,
                delete=True,
            )
        return ". ".join([title, *(f"{k.title()}, {v}" for k, v in details.items())])
    field = update[2].lower()
    if update.re is _CLEAR:
        if field not in details:
            return f"Project {number} has no saved {field}."
        old = details.pop(field)
        return _preview(
            f"{title}. Clear the {field}, {old}?",
            number=number,
            revision=revision,
            details=details,
        )
    value = update[3].strip()
    if not value or value.lower() == "to":
        return f"Provide a new {field} or say clear project {number} {field}."
    if field == "deadline":
        try:
            value = date.fromisoformat(value).isoformat()
        except ValueError:
            return "Use a valid deadline in YYYY-MM-DD format."
    before = f"Replace {details[field]} with" if field in details else "Set to"
    details[field] = value
    return _preview(
        f"{title}. {field.title()}. {before} {value}?",
        number=number,
        revision=revision,
        details=details,
    )


def execute(args: dict[str, Any]) -> str:
    with _lock, db() as con:
        if "handoff" in args:
            if (
                args.keys() != {"handoff", "number", "revision"}
                or args["handoff"] is not True
            ):
                return "Invalid handoff preview. Nothing was sent."
            row = con.execute(
                "SELECT name,details FROM projects WHERE id=? AND revision=?",
                (args["number"], args["revision"]),
            ).fetchone()
            if not row:
                return "That project changed. Ask for a new preview."
            name, raw = row
            details = json.loads(raw)
            task, deadline = details.get("task"), details.get("deadline")
            if not task:
                return "Set a project task before requesting a handoff preview."
            if any(looks_secret(value) for value in (name, task, deadline) if value):
                return "Sensitive content detected. No preview was read."
            due = f" Deadline: {deadline}." if deadline else ""
            return f"Local preview for {name}. Task: {task}.{due} Nothing was sent."
        if "name" in args:
            row = con.execute(
                "INSERT OR IGNORE INTO projects(name) VALUES (?)", (args["name"],)
            )
            return (
                f"Created project {row.lastrowid}."
                if row.rowcount
                else "That project already exists."
            )
        key = args["number"], args["revision"]
        if "details" in args:
            result = con.execute(
                "UPDATE projects SET details=?, revision=revision+1 "
                "WHERE id=? AND revision=?",
                (json.dumps(args["details"]), *key),
            )
        elif args.get("delete") is True:
            result = con.execute("DELETE FROM projects WHERE id=? AND revision=?", key)
        else:
            return "Unknown project action. No changes made."
        if result.rowcount != 1:
            return "That project changed. Ask to review it again."
    return "Project updated." if "details" in args else "Project deleted."
