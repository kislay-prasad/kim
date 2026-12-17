"""Record explicitly dictated app commands. No keyboard hooks or passive recording."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from ultron.server import window_layout, windows_apps
from ultron.server.ultron_safety import _lock, db, looks_secret

TOOLS: list[dict[str, Any]] = []
NAMES = {"voice_workflow"}
_NAME = r"([\w-]{1,32})"
_EDIT = re.compile(
    r"(record|edit) workflow " + _NAME + r"(?: step (\d{1,2}))? (?:to )?(.+)", re.I
)
_VIEW = re.compile(
    r"(show|dry run|dry-run|run|delete) workflow " + _NAME + r"(?: step (\d{1,2}))?",
    re.I,
)
_GUARD = re.compile(
    r"(?:record|edit|show|dry[ -]run|run|delete|list) workflows?\b", re.I
)
_HELP = "Try record workflow Atlas open Notepad, then dry run workflow Atlas."
_LIMIT = 10


@dataclass(frozen=True)
class Workflow:
    number: int
    name: str
    revision: int
    commands: tuple[str, ...]


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def command(text: str) -> tuple[str, dict[str, str]] | None:
    if len(text) > 140 or looks_secret(text):
        return None
    if label := windows_apps.requested(text):
        if window_layout.executable(label):
            return "open_app", {"name": label}
    if window_layout.requested(text):
        match = window_layout._FOCUS.fullmatch(text) or window_layout._PAIR.fullmatch(
            text
        )
        if match and all(window_layout.executable(s) for s in match.groups()):
            return "window_layout", {}
    return None


def get(name: str) -> Workflow | None:
    with _lock, db() as con:
        row = con.execute(
            "SELECT id,name,revision,commands FROM voice_workflows WHERE name=?",
            (name,),
        ).fetchone()
    if not row:
        return None
    steps = json.loads(row[3])
    if (
        not isinstance(steps, list)
        or not 1 <= len(steps) <= _LIMIT
        or not all(isinstance(step, str) and command(step) for step in steps)
    ):
        raise ValueError
    return Workflow(row[0], row[1], row[2], tuple(steps))


def replay(text: str) -> tuple[Workflow, int] | str | None:
    match = _VIEW.fullmatch(text)
    if not match or match[1].lower() != "run":
        return None
    flow = get(match[2])
    step = int(match[3] or 1)
    if not flow or not 1 <= step <= len(flow.commands):
        return "No matching workflow step."
    return flow, step


def run(name: str, args: dict[str, Any], said: str) -> str | dict[str, Any]:
    if re.fullmatch("list workflows", said, re.I):
        with _lock, db() as con:
            rows = con.execute(
                "SELECT name FROM voice_workflows ORDER BY name"
            ).fetchall()
        return (
            "Workflows: " + ", ".join(r[0] for r in rows) if rows else "No workflows."
        )
    match = _EDIT.fullmatch(said) or _VIEW.fullmatch(said)
    if not match or looks_secret(said):
        return _HELP
    op, label, number = match.groups()[:3]
    op = op.lower()
    existing = get(label)
    steps = list(existing.commands) if existing else []
    index = int(number or 0)
    if op == "record" and not number:
        if len(steps) >= _LIMIT:
            return "Maximum ten steps per workflow."
        steps.append(match[4])
        index = len(steps)
    elif not existing:
        return "No matching workflow."
    elif op == "edit" and 1 <= index <= len(steps):
        steps[index - 1] = match[4]
    elif op == "delete" and not number:
        steps = []
    elif op in ("show", "dry run", "dry-run") and not number:
        plan = ". ".join(f"Step {i}, {step}" for i, step in enumerate(steps, 1))
        return f"Plan only. Nothing run. {plan}. Say run workflow {label} step 1."
    else:
        return _HELP
    if steps and not command(steps[index - 1]):
        return "Record only a known app launch, focus or two-window arrangement."
    question = (
        f"Save step {index} of {label}, {steps[index - 1]}, without running it?"
        if steps
        else f"Delete workflow {label} and all its steps?"
    )
    return {
        "action": "voice_workflow",
        "confirm": question + " Say yes or cancel.",
        "args": {"original": existing, "steps": steps, "name": label},
    }


def execute(action: str, args: dict[str, Any]) -> str:
    old = args["original"]
    steps = args["steps"]
    with _lock, db() as con:
        if old is None:
            result = con.execute(
                "INSERT OR IGNORE INTO voice_workflows(name,commands) VALUES(?,?)",
                (args["name"], json.dumps(steps)),
            )
        elif not steps:
            result = con.execute(
                "DELETE FROM voice_workflows WHERE id=? AND revision=?",
                (old.number, old.revision),
            )
        else:
            result = con.execute(
                "UPDATE voice_workflows SET commands=?,revision=revision+1 "
                "WHERE id=? AND revision=?",
                (json.dumps(steps), old.number, old.revision),
            )
        if not result.rowcount:
            return "Workflow changed. Review again."
    return "Step saved. Nothing run." if steps else "Workflow deleted."
