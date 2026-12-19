"""Approved read-only Gmail summaries. Untrusted headers never become commands."""

from __future__ import annotations

import imaplib
import re
import ssl
from collections import Counter
from email import policy
from email.parser import BytesHeaderParser
from typing import Any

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


def requested(text: str) -> bool:
    return bool(_REQUEST.fullmatch(text.strip().rstrip("?.!")))


def prepare(args: dict[str, Any]) -> dict[str, Any]:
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


def summary(limit: int) -> str:
    from ultron.server.ultron_brain import _creds

    counts: Counter[str] = Counter()
    try:
        address, password = _creds()
    except RuntimeError:
        return "Gmail is not configured. No connection made."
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
    if not ids:
        return "No unread messages in your Gmail inbox."
    groups = ", ".join(f"{label} {count}" for label, count in sorted(counts.items()))
    return (
        f"{len(ids)} unread. Estimated groups for the latest {sum(counts.values())}. "
        f"{groups}. No mail was changed."
    )
