"""Review the assistant's existing SQLite memories without copying them elsewhere."""

from __future__ import annotations

import re
import time
from typing import Any

from ultron.server.ultron_safety import _lock, db, looks_secret


def entries() -> list[dict[str, Any]]:
    with _lock, db() as con:
        rows = con.execute(
            "SELECT id, fact, ts FROM memory ORDER BY ts DESC"
        ).fetchall()
    return [{"id": i, "fact": text, "timestamp": ts} for i, text, ts in rows]


def preview(said: str) -> str | dict[str, Any]:
    change = re.fullmatch(
        r"(?:edit|change|update) memory (\d{1,15}) to (.+)", said, re.I
    )
    remove = re.fullmatch(r"(?:forget|delete|remove) memory (\d{1,15})", said, re.I)
    if not (match := change or remove):
        return "Say delete memory followed by its number from Saved memories."
    number = int(match[1])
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
            result = con.execute(
                "UPDATE OR IGNORE memory SET fact=?, ts=? "
                "WHERE id=? AND fact=? AND ts=?",
                (new, time.time(), *key),
            )
        if result.rowcount != 1:
            return (
                "That memory changed or the replacement already exists. No change made."
            )
    return "Memory deleted." if new is None else "Memory updated."
