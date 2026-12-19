"""Local post drafts. Scheduling requests review and never authorizes publication."""

from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Any

from ultron.server import voice_numbers
from ultron.server.ultron_safety import _lock, db, looks_secret

_GUARD = re.compile(
    r"(?:draft|write|edit|delete|read|schedule|cancel|show|list|publish|send|post) "
    r"(?:(?:a|the|my|all|scheduled|social|media|draft) )*posts?\b",
    re.I,
)
_CREATE = re.compile(r"(?:draft|write) (?:a )?(?:social )?post (?:saying )?(.+)", re.I)
# Prefer the shortest number so "edit post one to saying hello" keeps the body.
_WORDS = r"[a-z]+(?:[ -][a-z]+)??"
_POST = rf"(?:social )?post (?:number )?([0-9]{{1,10}}|{_WORDS})"
_EDIT = re.compile(rf"edit {_POST} (?:to|saying) (.+)", re.I)
_LIST = re.compile(r"(?:show|list) (?:my )?(scheduled )?(?:social )?posts?", re.I)
_SELECT = re.compile(rf"(read|delete|cancel|publish|send) {_POST}", re.I)
_SCHEDULE = re.compile(
    rf"schedule {_POST} (?:for review )?in "
    rf"([0-9]{{1,5}}|{_WORDS}) (minutes?|hours?)",
    re.I,
)
_HELP = "Try draft a post saying hello or list social posts. Publishing is off."


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def _status(due: float | None) -> str:
    if due is None:
        return "unscheduled"
    return f"review {datetime.fromtimestamp(due):%d %b %Y at %H:%M}"


def prepare(text: str) -> str | dict[str, Any]:
    args: dict[str, Any] = {}
    if not (_CREATE.fullmatch(text) or _EDIT.fullmatch(text)):
        text = text.rstrip("?.!")
    if listing := _LIST.fullmatch(text):
        if listing[1]:
            prompt = (
                "Read scheduled post numbers and review times aloud, earliest first?"
            )
            args["op"] = "scheduled"
        else:
            prompt = "Read local post numbers and review times aloud?"
            args["op"] = "list"
    else:
        create, edit, select, schedule = (
            _CREATE.fullmatch(text),
            _EDIT.fullmatch(text),
            _SELECT.fullmatch(text),
            _SCHEDULE.fullmatch(text),
        )
        if not any((create, edit, select, schedule)):
            return _HELP
        if create or edit:
            body = (create[1] if create else edit[2]).strip()
            if (
                not body
                or len(body) > 280
                or not body.isprintable()
                or looks_secret(body)
            ):
                return "Use up to 280 printable characters without sensitive details."
            args["body"] = body
        if create:
            args["op"] = "create"
            prompt = f"Save this draft locally without publishing? {body}"
        else:
            if edit:
                op, number = "edit", voice_numbers.number(edit[1])
            elif schedule:
                op, number = "schedule", voice_numbers.number(schedule[1])
            else:
                op, number = select[1].lower(), voice_numbers.number(select[2])
            if op in ("publish", "send"):
                return "Publishing is off. The local review queue cannot send posts."
            if not number:
                return _HELP
            with _lock, db() as con:
                row = con.execute(
                    "SELECT revision FROM social_drafts WHERE id=?", (number,)
                ).fetchone()
            if not row:
                return "No such local post."
            args.update(op=op, number=number, revision=row[0])
            if schedule:
                amount = voice_numbers.number(schedule[2])
                if amount is None:
                    return _HELP
                minutes = amount * (60 if schedule[3].lower().startswith("hour") else 1)
                if not 1 <= minutes <= 10080:
                    return "Choose a review in one minute to seven days."
                due = time.time() + minutes * 60
                args["due"] = due
                prompt = (
                    f"Set post {number} for {_status(due)}? "
                    "This replaces any reminder and never publishes."
                )
            elif edit:
                prompt = f"Replace post {number} and clear any reminder? {body}"
            elif op == "cancel":
                prompt = (
                    f"Cancel the review reminder for post {number} and keep the draft?"
                )
            elif op == "read":
                prompt = f"Read local post {number} aloud?"
            else:
                prompt = f"Delete local post {number} and any review reminder?"
    return {
        "action": "social_draft",
        "args": args,
        "confirm": prompt + " Say yes or cancel.",
    }


def execute(args: dict[str, Any]) -> str:
    op = args["op"]
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")
        if op in {"list", "scheduled"}:
            if op == "scheduled":
                rows = con.execute(
                    "SELECT id,due FROM social_drafts "
                    "WHERE due IS NOT NULL ORDER BY due,id"
                ).fetchall()
                if not rows:
                    return "No scheduled post reviews."
            else:
                rows = con.execute(
                    "SELECT id,due FROM social_drafts ORDER BY id"
                ).fetchall()
            return (
                ". ".join(f"Post {n}, {_status(due)}" for n, due in rows)
                or "No local posts."
            )
        if op == "create":
            if con.execute("SELECT COUNT(*) FROM social_drafts").fetchone()[0] >= 20:
                return "Draft queue full. Review your twenty posts."
            cur = con.execute(
                "INSERT INTO social_drafts(body) VALUES (?)", (args["body"],)
            )
            return f"Saved local post {cur.lastrowid}. Nothing published."
        n = args["number"]
        row = con.execute(
            "SELECT body FROM social_drafts WHERE id=? AND revision=?",
            (n, args["revision"]),
        ).fetchone()
        if not row:
            return "Post changed. Review again."
        if op == "read":
            return f"Draft {n}. {row[0]}"
        if op == "delete":
            con.execute("DELETE FROM social_drafts WHERE id=?", (n,))
            return "Local draft deleted."
        if op not in {"schedule", "cancel", "edit"}:
            return "Unsupported post operation."
        due = args["due"] if op == "schedule" else None
        if due is not None and due <= time.time():
            return "Review time passed. Schedule again."
        body = args["body"] if op == "edit" else row[0]
        con.execute(
            "UPDATE social_drafts SET body=?,due=?,revision=revision+1 WHERE id=?",
            (body, due, n),
        )
        return f"Updated post {n}, {_status(due)}. Nothing published."


def take_reviews() -> list[dict[str, Any]]:
    now = time.time()
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")
        ids = con.execute(
            "SELECT id FROM social_drafts WHERE due<=? ORDER BY due", (now,)
        ).fetchall()
        con.execute(
            "UPDATE social_drafts SET due=NULL,revision=revision+1 WHERE due<=?", (now,)
        )
    return [
        {
            "kind": "reminder",
            "text": f"Post {n} is ready for review. Nothing published.",
            "ts": now,
        }
        for (n,) in ids
    ]
