"""One approved search of selected local export folders. No retained index."""

from __future__ import annotations

import os
import re
import threading
from email import policy
from email.parser import BytesHeaderParser
from pathlib import Path
from typing import Any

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
_MAX_ENTRIES = 50
_MAX_BYTES = 65536


def requested(text: str) -> bool:
    return bool(_PREFIX.match(text))


def _identity(name: str) -> tuple[int, int] | None:
    return files.directory_id(files._HOME / _ROOT / name)


def prepare(text: str) -> str | dict[str, Any]:
    match = _COMMAND.fullmatch(text)
    if not match or looks_secret(match[2]):
        return _HELP
    selection = re.sub(r"[, ]+", " ", match[1].lower()).strip()
    if not re.fullmatch(
        r"(?:files|mail|messages)(?: (?:and )?(?:files|mail|messages))*", selection
    ):
        return _HELP
    names = [name.title() for name in selection.split() if name != "and"]
    if len(set(names)) != len(names):
        return _HELP
    roots = {name: _identity(name) for name in names}
    if not all(roots.values()):
        return "Use folders in Documents/KIM Search named " + ", ".join(names)
    return {
        "action": "local_files",
        "args": {"search": roots, "query": match[2]},
        "confirm": (
            f"Search locally for {match[2]} once in Documents/KIM Search, "
            f"only in {', '.join(names)}? Read small exports and speak matching "
            "filenames and locations. No subfolders or saved index. Say yes or cancel."
        ),
    }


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
        return any(_identity(name) != identity for name, identity in roots.items())

    if not isinstance(stop, threading.Event) or stop.is_set() or changed():
        return "Search stopped or a folder changed. Ask again."
    terms = args["query"].casefold().split()
    hits = []
    skipped = False
    for name in roots:
        if stop.is_set() or _identity(name) != roots[name]:
            return "Search stopped or a folder changed. Results discarded."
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
                    return "Search stopped or a folder changed. Results discarded."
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
        return "Search stopped or a folder changed. Results discarded."
    result = " ".join(hits) or "No matches in the searched exports."
    if skipped:
        result += " Some files could not be searched safely."
    return result
