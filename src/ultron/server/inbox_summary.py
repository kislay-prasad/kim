"""Approved read-only Gmail summaries. Untrusted headers never become commands."""

from __future__ import annotations

import hashlib
import imaplib
import json
import os
import re
import ssl
import time
from collections import Counter
from datetime import datetime
from email import policy
from email.parser import BytesHeaderParser
from typing import Any

from ultron.server.ultron_safety import _lock, db

_REQUEST = re.compile(
    r"(?:(?:check|summarize|summarise|sort|read|show)(?: me)? (?:my |the )?"
    r"(?:unread )?(?:inbox|gmail|e-?mails?)|(?:my )?inbox summary)",
    re.I,
)
_GROUPS = (
    ("receipts", re.compile(r"\b(receipt|invoice|payment|order confirmation)\b", re.I)),
    ("calendar", re.compile(r"\b(invitation|meeting|rescheduled|rsvp)\b", re.I)),
    ("updates", re.compile(r"\b(newsletter|digest|weekly update)\b", re.I)),
)


_SAVED = re.compile(
    r"(?:(?P<save>(?:check and )?save) (?:my )?inbox summary|"
    r"(?P<local>read|show|what is|what's|delete|forget) (?:my )?saved inbox summary)\b",
    re.I,
)
_CHANGED = "The account or saved summary changed. Please ask again."
_LABELS = ("calendar", "other", "receipts", "updates")


def _account() -> str:
    return os.environ.get("GMAIL_ADDRESS", "").strip()


def _key(address: str) -> str:
    return "inbox_counts:" + hashlib.sha256(address.encode()).hexdigest()


def _snapshot(con, key: str) -> str | None:
    row = con.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
    return row[0] if row else None


def _revision(raw: str | None) -> str | None:
    if raw is None:
        return None
    return hashlib.sha256(raw.encode()).hexdigest()


def requested(text: str) -> bool:
    value = text.strip().rstrip("?.!")
    return bool(_REQUEST.fullmatch(value) or _SAVED.match(value))


def prepare(args: dict[str, Any], said: str = "") -> dict[str, Any] | str:
    # Only a direct, complete voice command can opt in to saved counts.
    value = said.strip().rstrip("?.!")
    if _SAVED.match(value):
        if not (match := _SAVED.fullmatch(value)):
            return "Ask for one inbox operation at a time."
        if not (address := _account()):
            return "Configure your Gmail address first. No connection made."
        key = _key(address)
        with _lock, db() as con:
            previous = _revision(_snapshot(con, key))
        if match["save"]:
            op = "save"
            prompt = (
                "Connect to Gmail, group up to five unread subjects locally and "
                "replace this account's saved counts and time until deleted? "
                "No messages will be saved or marked read."
            )
        elif previous is None:
            return "No saved inbox summary for this account."
        elif match["local"].lower() in {"delete", "forget"}:
            op = "delete"
            prompt = "Delete the local inbox counts? No email will be changed."
        else:
            op = "read"
            prompt = "Read the saved inbox counts aloud offline? Others may hear."
        return {
            "action": "check_email",
            "args": {"op": op, "key": key, "previous": previous},
            "confirm": prompt + " Say yes or cancel.",
        }
    limit = args.get("limit", 5)
    limit = max(1, min(limit, 10)) if type(limit) is int else 5
    return {
        "action": "check_email",
        "args": {"limit": limit},
        "confirm": (
            f"Connect to Gmail and group up to {limit} recent unread subjects locally? "
            "I will read counts only and leave messages unread. Say yes or cancel."
        ),
    }


def _group(raw: bytes) -> str:
    message = BytesHeaderParser(policy=policy.default).parsebytes(raw[:4096])
    subject = str(message.get("Subject", ""))
    return next((label for label, match in _GROUPS if match.search(subject)), "other")


def _format(total: int, counts: Counter[str]) -> str:
    if not total:
        return "No unread messages in your Gmail inbox."
    groups = ", ".join(f"{label} {count}" for label, count in sorted(counts.items()))
    return (
        f"{total} unread. Estimated groups for the latest {sum(counts.values())}. "
        f"{groups}. No mail was changed."
    )


def _offline(raw: str) -> str:
    # Local data is untrusted. Only speak numbers and fixed labels.
    try:
        if len(raw) > 256:
            raise ValueError
        stamp, total, *values = json.loads(raw)
        if (
            len(values) != len(_LABELS)
            or any(type(n) is not int or n < 0 for n in (stamp, total, *values))
            or total > 2**32 - 1
            or sum(values) != min(total, 5)
        ):
            raise ValueError
        saved = datetime.fromtimestamp(stamp / 1_000_000_000)
    except (ValueError, TypeError, OSError, OverflowError, RecursionError):
        return "Could not verify the saved counts. Please refresh or delete them."
    counts = Counter({k: n for k, n in zip(_LABELS, values, strict=True) if n})
    return (
        f"Saved {saved:%d %b %Y at %H:%M} local time. This may be out of date. "
        + _format(total, counts)
    )


def execute(args: dict[str, Any]) -> str:
    if "op" not in args:
        return summary(args["limit"])
    op, key = args["op"], args["key"]
    if key != _key(_account()):
        return _CHANGED
    if op == "save":
        with _lock, db() as con:
            if _revision(_snapshot(con, key)) != args["previous"]:
                return _CHANGED
        return summary(5, save=args)
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")
        raw = _snapshot(con, key)
        if raw is None or _revision(raw) != args["previous"] or key != _key(_account()):
            return _CHANGED
        if op == "delete":
            con.execute("DELETE FROM kv WHERE k=?", (key,))
            return "Saved inbox summary deleted. No email was changed."
        if op == "read":
            return _offline(raw)
    return "Unsupported inbox operation."


def summary(limit: int, *, save: dict[str, Any] | None = None) -> str:
    from ultron.server.ultron_brain import _creds

    counts: Counter[str] = Counter()
    try:
        address, password = _creds()
    except RuntimeError:
        return "Gmail is not configured. No connection made."
    if save and _key(address) != save["key"]:
        return _CHANGED
    try:
        with imaplib.IMAP4_SSL(
            "imap.gmail.com", ssl_context=ssl.create_default_context(), timeout=20
        ) as mailbox:
            mailbox.login(address, password)
            status, _ = mailbox.select("INBOX", readonly=True)
            if status != "OK":
                raise ValueError
            status, data = mailbox.uid("search", None, "UNSEEN")
            if status != "OK" or not data or not isinstance(data[0], bytes):
                raise ValueError
            ids = data[0].split()
            for uid in reversed(ids[-limit:]):
                if not uid.isdigit():
                    raise ValueError
                status, rows = mailbox.uid(
                    "fetch", uid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT)]<0.4096>)"
                )
                if status != "OK" or not rows or not isinstance(rows[0], tuple):
                    raise ValueError
                counts[_group(rows[0][1])] += 1
    except (
        OSError,
        imaplib.IMAP4.error,
        ValueError,
        TypeError,
        IndexError,
        LookupError,
    ):
        return "Could not verify the Gmail summary. Check the connection and account."
    result = _format(len(ids), counts)
    if not save:
        return result
    key = save["key"]
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")
        if (
            key != _key(_account())
            or _revision(_snapshot(con, key)) != save["previous"]
        ):
            return _CHANGED
        data = [time.time_ns(), len(ids), *(counts[label] for label in _LABELS)]
        con.execute(
            "INSERT OR REPLACE INTO kv(k,v) VALUES (?,?)", (key, json.dumps(data))
        )
    return f"Saved inbox counts locally. {result}"
