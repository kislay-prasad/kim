"""One approved search of selected local export folders. No retained index."""

from __future__ import annotations

import os
import re
import threading
from email import policy
from email.parser import BytesHeaderParser
from pathlib import Path
from typing import Any

from ultron.server import app_tracker, voice_modes
from ultron.server import voice_files as files
from ultron.server.ultron_safety import looks_secret

_ROOT = Path("Documents") / "KIM Search"
_TYPES = {
    "Files": {".md", ".txt"},
    "Mail": {".eml"},
    "Messages": {".txt"},
}
_PREFIX = re.compile(r"search (?:my )?local\b", re.I)
_COMMAND = re.compile(r"search (?:my )?local (.{1,50}?) for ([\w][\w '-]{1,79})", re.I)
_HELP = "Try search local files, mail and messages for Atlas."
_SOURCE = r"(?:files|mail|messages|activity)"
_STOPPED = "Search stopped or the selection changed. Results discarded."
_MAX_ENTRIES = 50
_MAX_BYTES = 65536


def requested(text: str) -> bool:
    return bool(_PREFIX.match(text))


def _identity(name: str) -> tuple[int, int] | None:
    return files.directory_id(files._HOME / _ROOT / name)


def prepare(session: str, text: str) -> str | dict[str, Any]:
    match = _COMMAND.fullmatch(text)
    if not match or looks_secret(match[2]):
        return _HELP
    selection = re.sub(r"[, ]+", " ", match[1].lower()).strip()
    if not re.fullmatch(rf"{_SOURCE}(?: (?:and )?{_SOURCE})*", selection):
        return _HELP
    names = [name.title() for name in selection.split() if name != "and"]
    if len(set(names)) != len(names):
        return _HELP
    activity = "Activity" in names
    if activity:
        if not voice_modes.allows(session, "local_activity"):
            return voice_modes.DENIED
        names.remove("Activity")
    roots = {name: _identity(name) for name in names}
    if not all(roots.values()):
        return "Use folders in Documents/KIM Search named " + ", ".join(names)
    args: dict[str, Any] = {"search": roots, "query": match[2]}
    prompts = [f"Search locally for {match[2]} once?"]
    if names:
        prompts.append(
            f"In Documents/KIM Search, only in {', '.join(names)}, read small "
            "exports and speak matching filenames and locations. No subfolders."
        )
    if activity:
        args["activity_scope"] = app_tracker.search_scope()
        prompts.append(
            "Read matching app names and estimated minutes from the last seven days "
            "of saved totals. Tracking settings stay unchanged."
        )
    prompts.append("No saved index. Say yes or cancel.")
    return {"action": "local_files", "args": args, "confirm": " ".join(prompts)}


def _location(entry: files.File, source: str, terms: list[str]) -> str | None:
    def matches(value: str) -> bool:
        folded = value.casefold()
        return all(term in folded for term in terms)

    if source == "Mail":
        data = files._checked_bytes(entry, _MAX_BYTES)
        headers = BytesHeaderParser(policy=policy.default).parsebytes(data)
        subjects = headers.get_all("subject", [])
        if headers.defects or len(subjects) != 1 or subjects[0].defects:
            raise ValueError
        subject = str(subjects[0])
        files._validate_lines(subject, [subject])
        return "subject" if matches(subject) else None

    text = files._checked_text(entry).decode("utf-8-sig")
    if source == "Files" and matches(entry.path.stem):
        return "filename"
    for i, line in enumerate(text.splitlines(), 1):
        if matches(line):
            return f"line {i}"
    return None


def execute(args: dict[str, Any]) -> str:
    stop = args.get("stop")
    roots = args["search"]

    def changed() -> bool:
        if (
            "activity_scope" in args
            and args["activity_scope"] != app_tracker.search_scope()
        ):
            return True
        return any(_identity(name) != identity for name, identity in roots.items())

    if not isinstance(stop, threading.Event) or stop.is_set() or changed():
        return _STOPPED
    terms = args["query"].casefold().split()
    hits = []
    skipped = False
    for name in roots:
        if stop.is_set() or _identity(name) != roots[name]:
            return _STOPPED
        folder = files._HOME / _ROOT / name
        found = []
        try:
            paths = []
            with os.scandir(folder) as entries:
                for item in entries:
                    if stop.is_set():
                        return "Search stopped."
                    if len(paths) == _MAX_ENTRIES:
                        return "Use at most 50 entries per folder. No results returned."
                    paths.append(Path(item.path))
            for path in paths:
                if stop.is_set() or _identity(name) != roots[name]:
                    return _STOPPED
                if path.suffix.lower() not in _TYPES[name]:
                    continue
                entry = files.inspect_file(path)
                if (
                    not entry
                    or entry.version[2] > _MAX_BYTES
                    or not path.name.isprintable()
                    or len(path.name) > 100
                ):
                    skipped = True
                    continue
                try:
                    location = _location(entry, name, terms)
                except (ValueError, OSError):
                    skipped = True
                    continue
                if location:
                    found.append(f"{path.name}, {location}")
        except OSError:
            return "Search folder unavailable. Check access and try again."
        if found:
            detail = ". ".join(sorted(found, key=str.casefold)[:3])
            hits.append(f"{name}, {len(found)} found. {detail}.")
    if stop.is_set() or changed():
        return _STOPPED
    if "activity_scope" in args:
        totals = app_tracker.search_totals(args["activity_scope"], terms)
        if totals is None or stop.is_set() or changed():
            return _STOPPED
        if totals:
            detail = ". ".join(totals[:3])
            hits.append(
                f"Activity, {len(totals)} found. Seven-day estimates. {detail}."
            )
    result = " ".join(hits) or "No matches in the selected sources."
    if skipped:
        result += " Some files could not be searched safely."
    return result
