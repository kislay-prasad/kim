"""Extract explicit decisions and action items from approved written notes only."""

from __future__ import annotations

import re
from typing import Any

from ultron.server import voice_files as files

_CAPTURE = re.compile(
    r"^(?!record workflow )(?:(?:can|could|would) you )?(?:please )?(?:start |begin )?"
    r"(?:record(?:ing)?|transcrib(?:e|ing)|capture|listen to|"
    r"take notes (?:on|during))\b"
    r".*\b(?:meetings?|calls?|conferences?|interviews?|zoom|teams)\b",
    re.I,
)
_COMMAND = re.compile(
    r"(summari[sz]e|review|list follow[ -]?ups (?:for|from)) (?:my )?"
    r"(meeting|call) notes (?:from |in )?file " + files._NUMBER,
    re.I,
)
_GUARD = re.compile(
    r"(?:summari[sz]e|review|list follow[ -]?ups (?:for|from)) (?:my )?"
    r"(?:meeting|call) notes\b",
    re.I,
)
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
    only_actions = match[1].lower().startswith("list")
    purpose = "follow-ups" if only_actions else "summary, decisions and follow-ups"
    return {
        "action": "local_files",
        "args": {"entry": entry, "notes": kind, "only_actions": only_actions},
        "confirm": (
            f"Read {entry.label} locally and speak the marked {kind} {purpose}? "
            "Confirm only if you have permission to use and read these notes aloud. "
            "No recording, sharing or saving. Say yes or cancel."
        ),
    }


def extract(args: dict[str, Any]) -> str:
    try:
        lines = files._read_lines(args["entry"])
    except (OSError, ValueError):
        return "Cannot read changed, sensitive or unsupported notes."
    groups: dict[str, list[str]] = {"Summary": [], "Decisions": [], "Follow-ups": []}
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
        if args["only_actions"] and label != "Follow-ups":
            continue
        cleaned = " ".join(body.split())
        if cleaned:
            groups[label].append(f"Line {number}. {cleaned}")
    if not any(groups.values()):
        return (
            "No matching markers. Use Summary, Decision or Action followed by a colon."
        )
    output = [f"Written {args['notes']} notes."]
    for label, items in groups.items():
        if not items:
            continue
        output.append(f"{label}, {len(items)}.")
        for item in items[:3]:
            output.append(
                item
                if len(item) <= 160
                else "Long entry. Check " + item.split(".")[0] + "."
            )
        if len(items) > 3:
            output.append(f"{len(items) - 3} more in the source.")
    return " ".join(output)
