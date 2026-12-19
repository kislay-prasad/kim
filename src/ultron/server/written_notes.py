"""Extract explicit decisions and action items from approved written notes only."""

from __future__ import annotations

import re
from typing import Any

from ultron.server import voice_files as files
from ultron.server import voice_numbers

_CAPTURE = re.compile(
    r"^(?!record workflow )(?:(?:can|could|would) you )?(?:please )?(?:start |begin )?"
    r"(?:record(?:ing)?|transcrib(?:e|ing)|capture|listen to|"
    r"take notes (?:on|during))\b"
    r".*\b(?:meetings?|calls?|conferences?|interviews?|zoom|teams)\b",
    re.I,
)
_PREFIX = (
    r"(?:summari[sz]e|review|list (follow[ -]?ups|decisions|summaries) (?:for|from)) "
    r"(?:my )?(meeting|call) notes\b"
)
_GUARD = re.compile(_PREFIX, re.I)
_COMMAND = re.compile(
    _PREFIX
    + r" (?:from |in )?file "
    + files._NUMBER
    + r"(?: page ([0-9]{1,4}|[a-z]{1,9}(?:[ -][a-z]{1,9})?))?",
    re.I,
)
_CATEGORIES = {
    "Summary": "summaries",
    "Decisions": "decisions",
    "Follow-ups": "follow-ups",
}
_PAGE_SIZE = 3
_MARKER = re.compile(
    r"^(?:[-*+]\s+)?(?:\*\*)?(summary|decision|decided|action(?: item)?|"
    r"follow[ -]?up|todo|next step)(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.+)",
    re.I,
)
_CHECKBOX = re.compile(r"^[-*+]\s+\[ \]\s+(.+)")
_OFF = "Meeting and call recording and transcription are off. Use written notes only."


def requested(text: str) -> bool:
    return bool(_CAPTURE.match(text) or _GUARD.match(text))


def prepare(session: str, text: str) -> str | dict[str, Any]:
    if _CAPTURE.match(text):
        return _OFF
    match = _COMMAND.fullmatch(text)
    entry = files.lookup(session, files._number(match[3])) if match else None
    if (
        not entry
        or entry.path.suffix.lower() not in {".txt", ".md"}
        or entry.version[2] > 65536
    ):
        return "Choose a written text or Markdown file up to 64 KiB. " + _OFF
    kind = match[2].lower()
    page = voice_numbers.number(match[4] or "1")
    if not page:
        return "Choose a page number starting at one."
    category = (match[1] or "").lower()
    if category.startswith("follow"):
        category = "follow-ups"
    purpose = category or "summary, decisions and follow-ups"
    return {
        "action": "local_files",
        "args": {
            "entry": entry,
            "notes": kind,
            "category": category,
            "page": page,
            "file_number": files._number(match[3]),
        },
        "confirm": (
            f"Read {entry.label} locally and speak the marked "
            f"{kind} {purpose}, page {page}? "
            "Confirm only if you have permission to use and read these notes aloud. "
            "No recording, sharing or saving. Say yes or cancel."
        ),
    }


def extract(args: dict[str, Any]) -> str:
    try:
        lines = files._read_lines(args["entry"])
    except (OSError, ValueError):
        return "Cannot read changed, sensitive or unsupported notes."
    groups: dict[str, list[str]] = {label: [] for label in _CATEGORIES}
    for number, line in enumerate(lines, 1):
        text = line.strip()
        if item := _CHECKBOX.fullmatch(text):
            label, body = "Follow-ups", item[1]
        elif match := _MARKER.fullmatch(text):
            tag, body = match[1].lower(), match[2]
            label = (
                "Summary"
                if tag == "summary"
                else "Decisions"
                if tag.startswith("dec")
                else "Follow-ups"
            )
        else:
            continue
        if args["category"] and args["category"] != _CATEGORIES[label]:
            continue
        cleaned = " ".join(body.split())
        if cleaned:
            groups[label].append(f"Line {number}. {cleaned}")
    if not any(groups.values()):
        return (
            "No matching markers. Use Summary, Decision or Action followed by a colon."
        )
    page = args["page"]
    start = (page - 1) * _PAGE_SIZE
    end = start + _PAGE_SIZE
    if all(len(items) <= start for items in groups.values()):
        return f"No entries on page {page}."
    output = [f"Written {args['notes']} notes. Page {page}."]
    for label, items in groups.items():
        if len(items) <= start:
            continue
        output.append(f"{label}, {len(items)}.")
        for item in items[start:end]:
            output.append(
                item
                if len(item) <= 160
                else "Long entry. Check " + item.split(".")[0] + "."
            )
        if len(items) > end:
            output.append(
                f"Say list {_CATEGORIES[label]} for {args['notes']} notes "
                f"from file {args['file_number']} page {page + 1}."
            )
    return " ".join(output)
