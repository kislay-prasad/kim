"""Review the assistant's existing SQLite memories without copying them elsewhere."""

from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime, timezone
from typing import Any

from ultron.server.ultron_safety import _lock, db, looks_secret, redact

_WORDS = (
    "one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty"
).split()
_NUMBER = r"(?:number )?([0-9]{1,15}|" + "|".join(_WORDS) + ")"
_READ = re.compile(r"(?:read|show|recall) (?:my )?memory\b|where did memory\b", re.I)
_SELECT = """
    SELECT m.id, m.fact, m.ts, s.created_at, COALESCE(s.source, 'unknown')
    FROM memory m LEFT JOIN memory_source s
    ON m.id=s.memory_id AND m.ts=s.updated_at
"""


def _number(token: str) -> int:
    return int(token) if token.isdigit() else _WORDS.index(token.lower()) + 1


def entries() -> list[dict[str, Any]]:
    with _lock, db() as con:
        rows = con.execute(_SELECT + " ORDER BY m.ts DESC, m.id DESC").fetchall()
    return [
        {
            "id": i,
            "fact": text,
            "timestamp": ts,
            "created_at": created,
            "source": source,
        }
        for i, text, ts, created, source in rows
    ]


def save(fact: str) -> None:
    stamp = time.time()
    with _lock, db() as con:
        result = con.execute(
            "INSERT OR IGNORE INTO memory (fact, ts) VALUES (?,?)", (fact, stamp)
        )
        if result.rowcount:
            con.execute(
                "INSERT OR REPLACE INTO memory_source VALUES (?,?,?,'approved_save')",
                (result.lastrowid, stamp, stamp),
            )


def requested(said: str) -> bool:
    return bool(_READ.match(said))


def preview_read(said: str) -> str | dict[str, Any]:
    origin = re.fullmatch("where did memory " + _NUMBER + " come from", said, re.I)
    match = origin or re.fullmatch(
        r"(?:read|show|recall) (?:my )?memory " + _NUMBER, said, re.I
    )
    if not match or not (number := _number(match[1])):
        return "Say read memory followed by one saved memory number."
    with _lock, db() as con:
        row = con.execute("SELECT ts,fact FROM memory WHERE id=?", (number,)).fetchone()
    if not row:
        return "I couldn't find that memory."
    subject = "the source and dates of " if origin else ""
    return {
        "confirm": f"Read {subject}memory {number} aloud? Say yes or cancel.",
        "action": "recall",
        # Bind the short-lived approval even if a legacy writer reuses the timestamp.
        "args": {
            "id": number,
            "timestamp": row[0],
            "origin": bool(origin),
            "digest": hashlib.sha256(row[1].encode()).digest(),
        },
    }


def _date(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, timezone.utc).strftime("%d %B %Y UTC")


def read(args: dict[str, Any]) -> str:
    with _lock, db() as con:
        row = con.execute(
            _SELECT + " WHERE m.id=? AND m.ts=?", (args["id"], args["timestamp"])
        ).fetchone()
    if not row or hashlib.sha256(row[1].encode()).digest() != args["digest"]:
        return "That memory changed. Ask again."
    number, fact, stamp, created, source = row
    if not args["origin"]:
        return f"Memory {number}. {redact(fact)}"
    if source == "unknown":
        return f"Memory {number}. Original source and creation date unknown."
    history = (
        f"User-approved save on {_date(created)}."
        if created is not None
        else "Original source and creation date unknown."
    )
    if source == "approved_edit":
        history += f" Latest user-approved edit on {_date(stamp)}."
    return f"Memory {number}. {history}"


def preview(said: str) -> str | dict[str, Any]:
    change = re.fullmatch(
        r"(?:edit|change|update) memory " + _NUMBER + " to (.+)", said, re.I
    )
    remove = re.fullmatch(r"(?:forget|delete|remove) memory " + _NUMBER, said, re.I)
    if not (match := change or remove):
        return "Say delete memory followed by its number from Saved memories."
    number = _number(match[1])
    with _lock, db() as con:
        row = con.execute("SELECT fact,ts FROM memory WHERE id=?", (number,)).fetchone()
    if not row:
        return "I couldn't find that memory."
    old, stamp = row
    new = change[2].strip() if change else None
    if change and (not new or len(new) > 300 or looks_secret(new)):
        return "Use a short memory without passwords, codes or keys."
    question = (
        f"Replace memory {number}, {old}, with {new}?"
        if change
        else f"Delete memory {number}, {old}?"
    )
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "revise_memory",
        "args": {"id": number, "old": old, "timestamp": stamp, "new": new},
    }


def apply_change(args: dict[str, Any]) -> str:
    key = args["id"], args["old"], args["timestamp"]
    new = args["new"]
    with _lock, db() as con:
        if new is None:
            result = con.execute(
                "DELETE FROM memory WHERE id=? AND fact=? AND ts=?", key
            )
        else:
            stamp = time.time()
            result = con.execute(
                "UPDATE OR IGNORE memory SET fact=?, ts=? "
                "WHERE id=? AND fact=? AND ts=?",
                (new, stamp, *key),
            )
            if result.rowcount:
                con.execute(
                    "INSERT INTO memory_source VALUES (?,NULL,?,'approved_edit') "
                    "ON CONFLICT(memory_id) DO UPDATE SET "
                    "created_at=CASE WHEN updated_at=? THEN created_at END, "
                    "updated_at=excluded.updated_at, source=excluded.source",
                    (args["id"], stamp, args["timestamp"]),
                )
        if result.rowcount != 1:
            return (
                "That memory changed or the replacement already exists. No change made."
            )
    return "Memory deleted." if new is None else "Memory updated."
