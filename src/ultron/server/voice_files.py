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
from typing import Any, Callable

from ultron.server import voice_folders, word_comparison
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
_BRIEF_GUARD = re.compile(r"(?:make|create|write) (?:a )?local research brief\b", re.I)
_BRIEF = re.compile(_BRIEF_GUARD.pattern + " from file " + _NUMBER, re.I)
_COMPARE = re.compile(
    "compare files? " + _NUMBER + " (?:with |and )(?:file )?" + _NUMBER, re.I
)
_DECK_GUARD = re.compile(
    r"(?:make|create|build) (?:a )?(?:slide deck|presentation|power ?point)\b", re.I
)
_DECK = re.compile(_DECK_GUARD.pattern + r" from (?:outline )?file " + _NUMBER, re.I)
_OPEN = re.compile("open file " + _NUMBER, re.I)
_MOVE = re.compile("move file " + _NUMBER + r" to (?:my )?([\w -]+)", re.I)
_RENAME = re.compile(
    "rename file " + _NUMBER + r" (?:to|as) ([a-z0-9][a-z0-9 _-]{0,63})",
    re.I | re.ASCII,
)
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])", re.I)
_GUARD = re.compile(
    r"(?:compare files?\b|find (?:my )?(?:\w+ )?files?|(?:open|move|rename) file)\b",
    re.I,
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
        _history.pop(session, None)


def matches(text: str) -> bool:
    from ultron.server import (
        audio_studio,
        developer_tests,
        local_search,
        signed_skills,
        video_tools,
        wallpaper,
        written_notes,
    )

    return (
        voice_folders.requested(text)
        or local_search.requested(text)
        or wallpaper.requested(text)
        or written_notes.requested(text)
        or signed_skills.requested(text)
        or developer_tests.requested(text)
        or bool(_BRIEF_GUARD.match(text))
        or video_tools.requested(text)
        or audio_studio.requested(text)
        or text.casefold() != "open file explorer"
        and bool(_GUARD.match(text) or _BATCH.match(text) or _DECK_GUARD.match(text))
    )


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
    word = all(f.path.suffix.casefold() == ".docx" for f in (first, second))
    scope = ""
    if word:
        scope = (
            "Only Word body paragraphs and simple table cells. "
            "Headers, notes and formatting are excluded. "
        )
    for entry in (first, second):
        if word:
            if entry.version[2] > word_comparison.MAX_ARCHIVE:
                return "Choose two simple Word documents up to 2 MiB each."
        elif (
            entry.path.suffix.casefold() not in {".txt", ".md"}
            or entry.version[2] > 65536
        ):
            return "Choose text or Markdown up to 64 KiB each, or two DOCX files."
    return {
        "confirm": (
            f"{scope}Read {first.label} and {second.label} locally and speak changes? "
            "Say yes or cancel."
        ),
        "action": "local_files",
        "args": {"entry": first, "compare": second},
    }


def _checked_bytes(entry: File, limit: int) -> bytes:
    if inspect_file(entry.path) != entry:
        raise ValueError
    with entry.path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or inspect_file(entry.path) != entry:
        raise ValueError
    return raw


def _checked_text(entry: File) -> bytes:
    raw = _checked_bytes(entry, 65536)
    text = raw.decode("utf-8-sig")
    _validate_lines(text, text.splitlines())
    return raw


def _validate_lines(text: str, lines: list[str]) -> None:
    if len(lines) > 500 or any(not c.isprintable() and c not in "\t\r\n" for c in text):
        raise ValueError
    if looks_secret(text) or any(looks_secret(line) for line in lines):
        raise ValueError


def _comparison_lines(entry: File) -> list[str | word_comparison.Cell]:
    if entry.path.suffix.casefold() != ".docx":
        return _read_lines(entry)
    items = word_comparison.body_lines(
        _checked_bytes(entry, word_comparison.MAX_ARCHIVE)
    )
    lines = [item if isinstance(item, str) else item.text for item in items]
    text = "\n".join(lines)
    if len(text.encode("utf-8")) > 65536:
        raise ValueError
    _validate_lines(text, lines)
    if any(isinstance(item, word_comparison.Cell) for item in items):
        if looks_secret(" ".join(lines)) or looks_secret("".join(lines)):
            raise ValueError
    return items


def _describe(
    side: str, items: list[str | word_comparison.Cell], start: int, end: int
) -> str:
    section = items[start:end]
    if all(isinstance(item, str) for item in section):
        return f"{side} line {start + 1}: " + " / ".join(section)
    parts = []
    for index, item in enumerate(section, start + 1):
        if isinstance(item, str):
            parts.append(f"{side} line {index}: {item}")
        else:
            parts.append(
                f"{side} table {item.table} row {item.row} column {item.column}"
                + (f": {item.text}" if item.text else " is empty")
            )
    return " / ".join(parts)


def _read_lines(entry: File) -> list[str]:
    return _checked_text(entry).decode("utf-8-sig").splitlines()


def _compare(first: File, second: File) -> str:
    def current() -> bool:
        return inspect_file(first.path) == first and inspect_file(second.path) == second

    stale = "A file changed. Please search again."
    if not current():
        return stale
    try:
        before, after = _comparison_lines(first), _comparison_lines(second)
        if not current():
            return stale
    except (OSError, ValueError):
        if not current():
            return stale
        if first.path.suffix.casefold() == ".docx":
            return (
                "Cannot compare these Word files safely. Use simple paragraphs "
                "or rectangular tables without revisions or merges, up to "
                "500 paragraphs or cells and 64 KiB of text."
            )
        return "Cannot compare changed or unsafe text. Check format and 500-line limit."
    edits = [
        edit
        for edit in difflib.SequenceMatcher(
            None, before, after, autojunk=False
        ).get_opcodes()
        if edit[0] != "equal"
    ]
    word = first.path.suffix.casefold() == ".docx"
    if not edits:
        if word:
            return "Word body text matches. Other content was not compared."
        return (
            "The text lines match. Line endings and a leading UTF-8 marker are ignored."
        )
    parts = [f"Changed sections: {len(edits)}."]
    if word:
        parts.append("Word body only. Each line is a paragraph or cell.")
    for _, start, end, new_start, new_end in edits:
        detail = []
        if end > start:
            detail.append(_describe("Original", before, start, end))
        if new_end > new_start:
            detail.append(_describe("New", after, new_start, new_end))
        part = ". ".join(detail) + "."
        if sum(map(len, parts)) + len(part) > 1100 or len(parts) > 5:
            parts.append("Further changes omitted. Review the originals.")
            break
        parts.append(part)
    return " ".join(parts)


_BATCH = re.compile(
    r"(?:(?:move|rename) (?:the )?listed files|"
    r"undo (?:the )?(?:last )?(?:file (?:batch|change)|folder change))\b",
    re.I,
)
_PREFIX = re.compile(
    r"rename (?:the )?listed files with prefix ([a-z0-9][a-z0-9 -]{0,23})", re.I
)
_DEST = re.compile(r"move (?:the )?listed files to (?:my )?(\w+)", re.I)
_UNDO = re.compile(
    r"undo (?:the )?(?:last )?(?:file (?:batch|change)|folder change)", re.I
)


@dataclass(frozen=True)
class Change:
    source: File
    target: Path
    parent_id: tuple[int, int]
    folder_scope: str | None = None

    def ready(self) -> bool:
        if self.folder_scope:
            dest = voice_folders.destination(self.folder_scope)
            if dest is None or dest not in {
                self.source.path.parent,
                self.target.parent,
            }:
                return False
        return (
            inspect_file(self.source.path) == self.source
            and _parent_id(self.target) == self.parent_id
            and not os.path.lexists(self.target)
        )

    def reversed(self, parent: tuple[int, int]) -> "Change":
        moved = File(self.target, self.source.version)
        return Change(moved, self.source.path, parent, self.folder_scope)

    def intact(self) -> bool:
        return inspect_file(self.source.path) == self.source


def _parent_id(path: Path) -> tuple[int, int] | None:
    return directory_id(path.parent)


def directory_id(path: Path) -> tuple[int, int] | None:
    if not _safe(path):
        return None
    try:
        info = path.stat()
        if stat.S_ISDIR(info.st_mode):
            return info.st_dev, info.st_ino
    except OSError:
        return None
    return None


Plan = tuple[Change, ...]
_history: dict[str, tuple[float, list[Plan]]] = {}
_batch_lock = threading.Lock()


def _preview(session: str, text: str) -> str | dict[str, Any]:
    undo = bool(_UNDO.fullmatch(text))
    with _lock:
        now = time.monotonic()
        for key in [k for k, (expiry, _) in _history.items() if expiry <= now]:
            _history.pop(key)
        history = _history.get(session, (0, []))[1]
        expires, files = _recent.get(session, (0, []))
        if undo:
            if not history:
                return "No recent file batch to undo."
            plan = history[-1]
        elif expires <= now or not files:
            return "Search again before changing the listed files."
    if not undo:
        prefix = _PREFIX.fullmatch(text)
        move = _DEST.fullmatch(text)
        folder = _folder(move[1]) if move else None
        if prefix:
            if looks_secret(prefix[1]) or _SECRET_FILE.search(prefix[1]):
                return "Choose a non-sensitive prefix."
        elif folder is None:
            return "Choose a local folder or use a short plain prefix."
        steps = []
        for entry in files:
            if prefix:
                target = entry.path.with_name(prefix[1].strip() + "-" + entry.path.name)
            else:
                if folder is None:
                    return "Choose a local folder."
                target = folder / entry.path.name
            parent = _parent_id(target)
            if (
                not parent
                or _SECRET_FILE.search(target.name)
                or looks_secret(target.name)
            ):
                return "Cannot safely change that file."
            steps.append(Change(entry, target, parent))
        plan = tuple(steps)
    if len({str(step.target).casefold() for step in plan}) != len(plan):
        return "Two files have the same destination. Narrow the search."
    if not all(step.ready() for step in plan):
        return "A file changed or a destination is occupied. Nothing moved."
    summary = ". ".join(
        f"{step.source.label} to {step.target.relative_to(_HOME)}" for step in plan
    )
    if len(summary) > 1200:
        return "The preview is too long. Narrow the search."
    verb = "Undo" if undo else "Apply"
    return {
        "confirm": f"{verb} {len(plan)} changes? {summary}. Say yes or cancel.",
        "action": "local_files",
        "args": {"session": session, "plan": plan, "undo": undo},
    }


def _rename(source: Path, target: Path) -> None:
    if os.name != "nt":
        raise OSError("Requires Windows no-overwrite rename")
    source.rename(target)


def _noun(plan: Plan) -> str:
    return "folder" if isinstance(plan[0], voice_folders.FolderChange) else "file"


def _apply(
    session: str,
    plan: Plan,
    undo: bool,
    allowed: Callable[[], bool],
    selected: int | None = None,
) -> str:
    with _batch_lock:
        with _lock:
            expiry, history = _history.get(session, (0, []))
            now = time.monotonic()
            if undo:
                if expiry <= now or not history or history[-1] != plan:
                    return "Undo expired. Nothing moved."
            else:
                expires, entries = _recent.get(session, (0, []))
                if selected is not None:
                    entries = entries[selected - 1 : selected]
                if expires <= now or entries != [step.source for step in plan]:
                    return "Search expired. Nothing moved."
                if session not in _history and len(_history) >= 128:
                    return "Undo history full. Nothing moved."
        if not all(step.ready() for step in plan):
            if selected and os.path.lexists(plan[0].target):
                noun = _noun(plan)
                return f"A {noun} already exists there. Nothing was moved."
            return (
                "A file or folder changed or a destination is occupied. Nothing moved."
            )
        verified = True
        reverse = []
        active_store = _history if undo else _recent
        failure = "Windows could not apply the change. Check the folders."
        for step in plan:
            with _lock:
                if session not in active_store:
                    break
            parent = _parent_id(step.source.path)
            if parent is None or not step.ready():
                break
            if not allowed() or time.monotonic() >= (expiry if undo else expires):
                failure = "Approval, permission or search expired. Nothing moved."
                break
            try:
                _rename(step.source.path, step.target)
            except OSError as exc:
                if getattr(exc, "winerror", None) in {32, 33}:
                    failure = "File locked. Close the app using it and search again."
                elif isinstance(exc, PermissionError):
                    failure = (
                        "Access denied. Check folder permissions and search again."
                    )
                elif isinstance(exc, FileExistsError):
                    failure = "A file already exists there. Nothing was moved."
                break
            back = step.reversed(parent)
            reverse.append(back)
            if not back.intact() or os.path.lexists(step.source.path):
                verified = False
                break
        if not reverse:
            return failure
        count = len(reverse)
        with _lock:
            if session not in active_store:
                return f"Session stopped after {count} changes. Check files manually."
            _recent.pop(session, None)
            if undo:
                history.pop()
                if count < len(plan):
                    history.append(plan[count:])
            else:
                history.append(tuple(reversed(reverse)))
            _history[session] = (time.monotonic() + _TTL, history[-5:])
        if not verified:
            return f"Stopped after {count} changes. Check the last file manually."
        if count < len(plan):
            if undo:
                return f"Undid {count} of {len(plan)} changes. Say undo file batch."
            return f"Stopped after {count} of {len(plan)} changes. Say undo file batch."
        if undo:
            return "Undid 1 change." if count == 1 else f"Undid {count} changes."
        if selected:
            renamed = plan[0].source.path.parent == plan[0].target.parent
            verb = "renamed" if renamed else "moved"
            noun = _noun(plan)
            return f"{noun.title()} {verb}. Say undo {noun} change within five minutes."
        return f"Applied {count} changes. Say undo file batch within five minutes."


def _deck_preview(session: str, text: str) -> str | dict[str, Any]:
    match = _DECK.fullmatch(text)
    if not match:
        return (
            "Search for a text outline, then say create a presentation from file one."
        )
    entry = lookup(session, _number(match[1]))
    if (
        not entry
        or entry.path.suffix.lower() not in {".txt", ".md"}
        or entry.version[2] > 65536
    ):
        return "Choose a recent UTF-8 TXT or Markdown outline up to 64 KiB."
    docs = _folder("Documents")
    if docs is None:
        return "Local Documents unavailable."
    target = docs / (entry.path.stem + ".pptx")
    parent = _parent_id(target)
    if not parent or os.path.lexists(target):
        return "Choose another name. Nothing overwritten."
    return {
        "confirm": (
            f"Read {entry.label} locally and create Documents/{target.name} "
            "with one slide per heading? Say yes or cancel."
        ),
        "action": "local_files",
        "args": {"entry": entry, "deck": target, "parent": parent},
    }


def _write_deck(entry: File, target: Path, parent: tuple[int, int]) -> str:
    from ultron.server import outline_deck

    try:
        slides = outline_deck.parse(_read_lines(entry))
        payload = outline_deck.render(slides)
        if _parent_id(target) != parent or inspect_file(entry.path) != entry:
            return "Source or destination changed. Ask again."
        with target.open("xb") as stream:
            stream.write(payload)
        if not inspect_file(target) or target.read_bytes() != payload:
            return "Check the output manually. File verification failed."
        return f"Created {len(slides)} slides in Documents/{target.name}."
    except FileExistsError:
        return "Destination already exists. Nothing overwritten."
    except ValueError:
        return "Cannot use that outline. " + outline_deck.HELP
    except (ImportError, OSError):
        return "Could not finish the presentation. Check Documents before retrying."


def prepare(session: str, text: str) -> str | dict[str, Any]:
    from ultron.server import (
        audio_studio,
        developer_tests,
        local_search,
        signed_skills,
        video_tools,
        wallpaper,
        written_notes,
    )

    if voice_folders.requested(text):
        return voice_folders.prepare(session, text)
    if local_search.requested(text):
        # Export results are locations only, never actionable file references.
        with _lock:
            _recent.pop(session, None)
        return local_search.prepare(session, text)
    if wallpaper.requested(text):
        return wallpaper.prepare(text)
    if written_notes.requested(text):
        return written_notes.prepare(session, text)
    if signed_skills.requested(text):
        return signed_skills.prepare(session, text)
    if developer_tests.requested(text):
        return developer_tests.prepare(session, text)
    if _BRIEF_GUARD.match(text):
        match = _BRIEF.fullmatch(text)
        entry = lookup(session, _number(match[1])) if match else None
        if (
            not entry
            or entry.path.suffix.lower() not in {".txt", ".md"}
            or entry.version[2] > 65536
        ):
            return "Try make a local research brief from file one."
        return {
            "confirm": (
                f"Read {entry.label} with local Ollama? The research role selects "
                "lines and the writer drafts a spoken brief. No web or saving. "
                "Say yes or cancel."
            ),
            "action": "local_files",
            "args": {"entry": entry, "brief": True},
        }
    if video_tools.requested(text):
        return video_tools.preview(session, text)
    if audio_studio.requested(text):
        return audio_studio.preview(session, text)
    if _DECK_GUARD.match(text):
        return _deck_preview(session, text)
    if _BATCH.match(text):
        return _preview(session, text)
    if match := _COMPARE.fullmatch(text):
        return _compare_preview(session, match)
    if match := _SEARCH.fullmatch(text):
        with _lock:
            _recent.pop(session, None)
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
    rename = _RENAME.fullmatch(text)
    match = move or rename or _OPEN.fullmatch(text)
    if not match:
        return _HELP
    number = _number(match[1])
    entry = lookup(session, number)
    if not entry:
        return "Search again. That file is missing, changed or expired."
    if move or rename:
        scope = None
        if move:
            folder = _folder(move[2])
            if folder is None:
                scope = move[2]
                folder = voice_folders.destination(scope)
            if folder is None:
                return "Choose an available folder without a file of that name."
            target = folder / entry.path.name
            verb = "Move"
        else:
            stem = match[2].strip()
            name = stem + entry.path.suffix
            if (
                _DEVICE.fullmatch(stem)
                or _SECRET_FILE.search(name)
                or looks_secret(stem)
                or looks_secret(name)
            ):
                return "Choose a non-sensitive name without an extension."
            target = entry.path.with_name(name)
            verb = "Rename"
        parent = _parent_id(target)
        if not parent or os.path.lexists(target):
            return "Choose an available folder or a different file name."
        question = f"{verb} {entry.label} to {target.relative_to(_HOME)}?"
        if len(question) > 1200:
            return "The preview is too long. Choose a shorter path."
        args = {
            "session": session,
            "plan": (Change(entry, target, parent, scope),),
            "undo": False,
            "selected": number,
        }
    else:
        question = f"Open {entry.label} with Windows? Programs and scripts can run."
        args = {"entry": entry, "open": True}
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "local_files",
        "args": args,
    }


def execute(args: dict[str, Any]) -> str:
    if "search" in args:
        from ultron.server import local_search

        return local_search.execute(args)
    if "wallpaper" in args:
        from ultron.server import wallpaper

        return wallpaper.execute(args)
    if "skill" in args:
        from ultron.server import signed_skills

        return signed_skills.execute(args)
    if "create_folder" in args:
        return voice_folders.create(
            args["create_folder"], args["parent"], args["allowed"]
        )
    if "plan" in args:
        return _apply(**args)
    entry = args["entry"]
    if not isinstance(entry, File) or inspect_file(entry.path) != entry:
        return "That file changed. Please search again."
    if "notes" in args:
        from ultron.server import written_notes

        return written_notes.extract(args)
    if "sources" in args:
        from ultron.server import developer_tests

        return developer_tests.execute(args)
    if "brief" in args:
        from ultron.server import research_brief

        return research_brief.execute(
            entry, args["session"], args["model"], args["stop"]
        )
    if "video" in args:
        from ultron.server import video_tools

        return video_tools.execute(args)
    if "audio" in args:
        from ultron.server import audio_studio

        return audio_studio.execute(args)
    if "deck" in args:
        return _write_deck(entry, args["deck"], args["parent"])
    if "compare" in args:
        return _compare(entry, args["compare"])
    try:
        if args.get("open") is not True:
            return "Request a fresh file preview."
        os.startfile(str(entry.path))
        return "Asked Windows to open the file."
    except (AttributeError, OSError):
        return "Windows could not complete that file action."
