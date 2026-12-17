"""Short-lived, conversation-scoped references to files in local user folders."""

from __future__ import annotations

import difflib
import os
import re
import stat
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ultron.server.ultron_safety import looks_secret

_HOME = Path.home()
_FOLDERS = ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music")
_SKIP = {"node_modules", "__pycache__", "venv", "appdata", "$recycle.bin"}
_SECRET_FILE = re.compile(
    r"(\.env\b|\.pem$|\.key$|\.pfx$|\.p12$|\.kdbx$|id_rsa|id_ed25519|password|passwd|secret|"
    r"credential|wallet|seed|recovery|cloud-keys|token)",
    re.I,
)
_SEARCH = re.compile(
    r"find (?:my )?(?:([a-z0-9]{1,8}) )?files?"
    r"(?: (?:called|named) (.+?))?(?: in (?:my )?([\w ]+))?",
    re.I,
)
_WORDS = "one two three four five six seven eight nine ten".split()
_NUMBER = r"(?:number )?([1-9]|10|" + "|".join(_WORDS) + ")"
_COMPARE = re.compile(
    "compare files? " + _NUMBER + " (?:with |and )(?:file )?" + _NUMBER, re.I
)
_OPEN = re.compile("open file " + _NUMBER, re.I)
_MOVE = re.compile("move file " + _NUMBER + r" to (?:my )?([\w ]+)", re.I)
_GUARD = re.compile(
    r"(?:compare files?\b|find (?:my )?(?:\w+ )?files?|(?:open|move) file)\b", re.I
)
_HELP = "Try find files named report in Documents, then open file 1."
_TTL = 300
_lock = threading.Lock()


@dataclass(frozen=True)
class File:
    path: Path
    version: tuple[int, int, int, int]

    @property
    def label(self) -> str:
        return str(self.path.relative_to(_HOME))


_recent: dict[str, tuple[float, list[File]]] = {}


def clear(session: str) -> None:
    with _lock:
        _recent.pop(session, None)


def matches(text: str) -> bool:
    return text.casefold() != "open file explorer" and bool(_GUARD.match(text))


def _safe(path: Path) -> bool:
    try:
        relative = path.relative_to(_HOME)
        if not relative.parts or relative.parts[0] not in _FOLDERS:
            return False
        cursor = _HOME
        for part in relative.parts:
            if (
                part.startswith(".")
                or part in {"..", "."}
                or part.casefold() in _SKIP
                or _SECRET_FILE.search(part)
                or looks_secret(part)
            ):
                return False
            cursor = cursor / part
            info = cursor.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & (
                stat.FILE_ATTRIBUTE_REPARSE_POINT
                | stat.FILE_ATTRIBUTE_HIDDEN
                | stat.FILE_ATTRIBUTE_SYSTEM
            ):
                return False
        return path.resolve(strict=True).is_relative_to(_HOME.resolve(strict=True))
    except (OSError, ValueError, RuntimeError):
        return False


def inspect_file(path: Path) -> File | None:
    if not _safe(path):
        return None
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
            return None
        return File(path, (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
    except OSError:
        return None


def _folder(label: str) -> Path | None:
    for name in _FOLDERS:
        if label.casefold() == name.casefold():
            directory = _HOME / name
            if _safe(directory) and directory.is_dir():
                return directory
    return None


def find_files(name: str = "", kind: str = "", folder: str = "") -> list[File]:
    hits = []
    scanned = 0
    words = name.casefold().split()
    for location in [folder] if folder else _FOLDERS:
        root = _folder(location)
        if root is None:
            continue
        for directory, dirs, files in os.walk(root, followlinks=False):
            current = Path(directory)
            dirs[:] = [
                d
                for d in dirs
                if len(current.parts) - len(root.parts) < 4 and _safe(current / d)
            ]
            for filename in files:
                scanned += 1
                if scanned > 60000:
                    break
                if kind and not filename.casefold().endswith("." + kind.casefold()):
                    continue
                if not all(w in filename.casefold() for w in words):
                    continue
                if entry := inspect_file(current / filename):
                    hits.append(entry)
            if scanned > 60000:
                break
        if scanned > 60000:
            break
    hits.sort(key=lambda entry: entry.version[-1], reverse=True)
    return hits[:10]


def lookup(session: str, number: int) -> File | None:
    with _lock:
        expires, files = _recent.get(session, (0, []))
        if expires <= time.monotonic() or not 1 <= number <= len(files):
            return None
        entry = files[number - 1]
    return entry if inspect_file(entry.path) == entry else None


def _number(label: str) -> int:
    return int(label) if label.isdigit() else _WORDS.index(label.casefold()) + 1


def _compare_preview(session: str, match: re.Match[str]) -> str | dict[str, Any]:
    first, second = (lookup(session, _number(label)) for label in match.groups())
    if not first or not second or first == second:
        return "Choose two different files from the latest search."
    for entry in (first, second):
        if (
            entry.path.suffix.casefold() not in {".txt", ".md"}
            or entry.version[2] > 65536
        ):
            return "Choose UTF-8 text or Markdown files up to 64 KiB each."
    return {
        "confirm": (
            f"Read {first.label} and {second.label} locally and read changes aloud? "
            "Say yes or cancel."
        ),
        "action": "local_files",
        "args": {"entry": first, "compare": second},
    }


def _read_lines(entry: File) -> list[str]:
    if inspect_file(entry.path) != entry:
        raise ValueError
    with entry.path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536 or inspect_file(entry.path) != entry:
        raise ValueError
    text = raw.decode("utf-8-sig")
    lines = text.splitlines()
    if len(lines) > 500 or any(not c.isprintable() and c not in "\t\r\n" for c in text):
        raise ValueError
    if looks_secret(text) or any(looks_secret(line) for line in lines):
        raise ValueError
    return lines


def _compare(first: File, second: File) -> str:
    try:
        before, after = _read_lines(first), _read_lines(second)
    except (OSError, ValueError):
        return "Cannot compare changed or unsafe text. Check format and 500-line limit."
    edits = [
        edit
        for edit in difflib.SequenceMatcher(
            None, before, after, autojunk=False
        ).get_opcodes()
        if edit[0] != "equal"
    ]
    if not edits:
        return (
            "The text lines match. Line endings and a leading UTF-8 marker are ignored."
        )
    parts = [f"Changed sections: {len(edits)}."]
    for _, start, end, new_start, new_end in edits:
        detail = []
        if end > start:
            detail.append(
                f"Original line {start + 1}: " + " / ".join(before[start:end])
            )
        if new_end > new_start:
            detail.append(
                f"New line {new_start + 1}: " + " / ".join(after[new_start:new_end])
            )
        part = ". ".join(detail) + "."
        if sum(map(len, parts)) + len(part) > 1100 or len(parts) > 5:
            parts.append("Further changes omitted. Review the originals.")
            break
        parts.append(part)
    return " ".join(parts)


def prepare(session: str, text: str) -> str | dict[str, Any]:
    if match := _COMPARE.fullmatch(text):
        return _compare_preview(session, match)
    if match := _SEARCH.fullmatch(text):
        clear(session)
        kind, name, folder = match.groups()
        if not folder:
            return "Choose Desktop, Documents, Downloads, Pictures, Videos or Music."
        if not _folder(folder):
            return "Choose an available local user folder."
        if name and (looks_secret(name) or len(name) > 100):
            return "Use a short, non-sensitive file name."
        hits = find_files(name or "", kind or "", folder)
        if not hits:
            return "I found no matching local files."
        with _lock:
            now = time.monotonic()
            for key in [k for k, (expires, _) in _recent.items() if expires <= now]:
                _recent.pop(key)
            if len(_recent) >= 128:
                return "Please try again later."
            _recent[session] = (now + _TTL, hits)
        return ". ".join(f"File {i}, {f.label}" for i, f in enumerate(hits, 1))
    move = _MOVE.fullmatch(text)
    match = move or _OPEN.fullmatch(text)
    if not match:
        return _HELP
    entry = lookup(session, _number(match[1]))
    if not entry:
        return "Search again. That file is missing, changed or expired."
    if move:
        target = _folder(move[2])
        if target is None or (target / entry.path.name).exists():
            return "Choose an available folder without a file of that name."
        question = f"Move {entry.label} to {target.name}?"
    else:
        question = f"Open {entry.label} with Windows? Programs and scripts can run."
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "local_files",
        "args": {"entry": entry, "destination": target.name if move else None},
    }


def execute(args: dict[str, Any]) -> str:
    entry = args["entry"]
    if not isinstance(entry, File) or inspect_file(entry.path) != entry:
        return "That file changed. Please search again."
    if "compare" in args:
        return _compare(entry, args["compare"])
    try:
        if args["destination"] is None:
            os.startfile(str(entry.path))
            return "Asked Windows to open the file."
        folder = _folder(args["destination"])
        if folder is None:
            return "The destination is unavailable."
        destination = folder / entry.path.name
        if destination.exists() or destination.is_symlink():
            return "A file already exists there. Nothing was moved."
        if os.name != "nt":
            return "Moving files requires Windows."
        # Windows rename refuses an existing destination, even if it just appeared.
        entry.path.rename(destination)
        return "File moved."
    except (AttributeError, OSError):
        return "Windows could not complete that file action."
