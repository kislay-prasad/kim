"""User-maintained project snapshots in the assistant's local database."""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from ultron.server.ultron_safety import _lock, db, looks_secret

_CREATE = re.compile(r"(?:add|create|start) (?:a )?project (?:called )?(.+)", re.I)
_LIST = re.compile(r"(?:list|show|read)(?: me)? (?:my )?projects", re.I)
_ITEM = re.compile(r"(show|read|delete) project (\d{1,12})", re.I)
_UPDATE = re.compile(
    r"(?:set|update) project (\d{1,12}) "
    r"(objective|decision|milestone|deadline|blocker|task) (?:to )?(.+)",
    re.I,
)
_HELP = "Try create project Atlas, then set project 1 objective to finish the design."


def matches(text: str) -> bool:
    return bool(
        _LIST.fullmatch(text)
        or re.match(
            r"(?:(?:add|create|start|show|read|delete|set|update) (?:a )?)?project\b",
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


def _preview(question: str, **args: Any) -> dict[str, Any]:
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "local_projects",
        "args": args,
    }


def prepare(text: str) -> str | dict[str, Any]:
    if _LIST.fullmatch(text):
        projects = snapshots()
        if not projects:
            return "You have no saved projects."
        return ". ".join(f"Project {p['id']}, {p['name']}" for p in projects[:8])
    if len(text) > 240 or looks_secret(text):
        return "Keep project entries short and leave out passwords, codes and keys."
    if create := _CREATE.fullmatch(text):
        name = create[1].strip()
        if not name or len(name) > 72:
            return "Use a project name up to 72 characters."
        return _preview(f"Create local project {name}?", name=name)
    item = _ITEM.fullmatch(text)
    update = _UPDATE.fullmatch(text)
    if not item and not update:
        return _HELP
    number = int(item[2] if item else update[1])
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
            )
        return ". ".join([title, *(f"{k.title()}, {v}" for k, v in details.items())])
    field, value = update[2].lower(), update[3].strip()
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
        else:
            result = con.execute("DELETE FROM projects WHERE id=? AND revision=?", key)
        if result.rowcount != 1:
            return "That project changed. Ask to review it again."
    return "Project updated." if "details" in args else "Project deleted."
