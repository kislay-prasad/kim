"""Versioned document copies with an integrity manifest in the shared local store."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path, PureWindowsPath
from typing import Any

from ultron.server import voice_files as files
from ultron.server import voice_numbers
from ultron.server.ultron_safety import _lock, db

_GUARD = re.compile(
    r"(?:back ?up|(?:restore|show|list|inspect) (?:my )?backups?)\b", re.I
)
_CREATE = re.compile(r"back ?up (?:the )?folder (.+?) in (?:my )?documents", re.I)
_WORDS = r"[a-z]{1,9}(?:[ -][a-z]{1,9})?"
_PAGE = r"(?: page ([1-9][0-9]{0,5}|" + _WORDS + "))?"
_LIST = re.compile(
    r"(?:list|show) (?:my )?backups"
    r"(?: (?:(?:on|from) )?(today|yesterday|[0-9]{4}-[0-9]{2}-[0-9]{2}))?" + _PAGE,
    re.I,
)
_ITEM = re.compile(
    r"(restore|inspect|show) backup (?:number )?([0-9]{1,12}|" + _WORDS + ")" + _PAGE,
    re.I,
)
_HELP = "Try back up folder Atlas in Documents, list backups or restore backup 1."
_LIMIT = 100 * 1024**2
_TYPES = {
    ".txt",
    ".md",
    ".csv",
    ".pdf",
    ".docx",
    ".xlsx",
    ".pptx",
    ".png",
    ".jpg",
    ".jpeg",
}
_STORE = "KIM Backups"


@dataclass(frozen=True)
class Tree:
    root: Path
    folders: tuple[Path, ...]
    items: tuple[files.File, ...]

    @property
    def size(self) -> int:
        return sum(entry.version[2] for entry in self.items)


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def _leaf(name: str) -> bool:
    return (
        bool(name)
        and name == name.strip()
        and not name.endswith(".")
        and not name.startswith(".")
        and not PureWindowsPath(name).is_reserved()
        and not re.search(r'[<>:"/\\|?*]', name)
        and name.isprintable()
    )


def _scan(root: Path) -> Tree:
    folders = []
    items = []
    total = 0

    def visit(folder: Path, depth: int) -> None:
        nonlocal total
        if depth > 8 or not files._safe(folder) or not folder.is_dir():
            raise ValueError
        for child in folder.iterdir():
            if (
                len(folders) + len(items) >= 200
                or not _leaf(child.name)
                or not files._safe(child)
            ):
                raise ValueError
            if child.is_dir():
                folders.append(child.relative_to(root))
                visit(child, depth + 1)
            else:
                entry = files.inspect_file(child)
                if entry is None or child.suffix.lower() not in _TYPES:
                    raise ValueError
                total += entry.version[2]
                if total > _LIMIT:
                    raise ValueError
                items.append(entry)

    visit(root, 0)
    if not items:
        raise ValueError
    return Tree(
        root, tuple(sorted(folders)), tuple(sorted(items, key=lambda f: f.path))
    )


def _row(number: int) -> tuple[Any, ...] | None:
    with _lock, db() as con:
        return con.execute(
            "SELECT source,version,manifest FROM folder_backups WHERE id=?", (number,)
        ).fetchone()


def _listing(raw: str | None, page: int) -> str:
    if raw and raw.lower() in {"today", "yesterday"}:
        day = date.today() - timedelta(days=int(raw.lower() == "yesterday"))
        prefix = day.isoformat()
    else:
        prefix = date.fromisoformat(raw).isoformat() if raw else ""
    with _lock, db() as con:
        rows = con.execute(
            "SELECT id,source,version FROM folder_backups WHERE version LIKE ? "
            "ORDER BY id DESC LIMIT 6 OFFSET ?",
            (prefix + "%", 5 * (page - 1)),
        ).fetchall()
    if not rows:
        return "No matching local backups."
    result = [
        f"Backup {n}, {source}, {version[:16]}." for n, source, version in rows[:5]
    ]
    if len(rows) > 5:
        when = f" on {prefix}" if prefix else ""
        result.append(f"Say list backups{when} page {page + 1} for more.")
    return " ".join(result)


def _prepare(text: str) -> str | dict[str, Any]:
    if listing := _LIST.fullmatch(text):
        page = voice_numbers.number(listing[2] or "1")
        if not page:
            return "Choose a backup page starting at one."
        try:
            return _listing(listing[1], page)
        except ValueError:
            return "Use today, yesterday or a valid date in YYYY-MM-DD format."
    docs = files._folder("Documents")
    if docs is None:
        return "Local Documents unavailable."
    store = docs / _STORE
    if os.path.lexists(store) and (not files._safe(store) or not store.is_dir()):
        raise ValueError
    if match := _CREATE.fullmatch(text):
        folder = match[1]
        if not _leaf(folder) or folder.casefold() == _STORE.casefold():
            return _HELP
        tree = _scan(docs / folder)
        version = datetime.now().strftime("%Y-%m-%d %H.%M.%S.%f")
        target = store / version
        purpose = f"Copy Documents/{folder} into Documents/{_STORE}/{version}"
        args = {"tree": tree, "target": target, "version": version}
    elif match := _ITEM.fullmatch(text):
        if match[1].lower() == "restore" and match[3]:
            return "Restore requires one whole backup number without a page."
        number = voice_numbers.number(match[2])
        page = voice_numbers.number(match[3] or "1")
        if not number or not page:
            return "Choose one backup number and a page starting at one."
        row = _row(number)
        if not row:
            return "No matching local backup."
        folder, version, _ = row
        if not _leaf(folder) or not re.fullmatch(
            r"\d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d\.\d{6}", version
        ):
            raise ValueError
        tree = _scan(store / version)
        if match[1].lower() != "restore":
            start = (page - 1) * 5
            if start >= len(tree.items):
                return f"No files on page {page} of backup {number}."
            names = [
                str(f.path.relative_to(tree.root))
                for f in tree.items[start : start + 5]
            ]
            more = (
                f". Say inspect backup {number} page {page + 1}."
                if start + 5 < len(tree.items)
                else ""
            )
            return (
                f"Backup {number}, {folder}, {version[:16]}, {len(tree.items)} files. "
                + ", ".join(names)
                + more
            )
        target = docs / f"{folder} restored {number}"
        purpose = (
            f"Restore backup {number} from {version[:16]} "
            f"into new Documents/{target.name}"
        )
        args = {"tree": tree, "target": target, "number": number, "row": row}
    else:
        return _HELP
    if os.path.lexists(target):
        return "Destination already exists. Nothing overwritten."
    return {
        "confirm": f"{purpose}? {len(tree.items)} files, {tree.size} bytes. "
        "Local unencrypted copy. Nothing overwritten. Say yes or cancel.",
        "action": "local_backup",
        "args": args,
    }


def prepare(text: str) -> str | dict[str, Any]:
    try:
        return _prepare(text)
    except (ValueError, OSError):
        return (
            "Cannot copy this folder. Choose visible local documents or images, "
            "up to 200 entries and 100 MiB, without links or protected names."
        )


def _stream(
    entry: files.File, stop: threading.Event, target: Path | None = None
) -> str:
    if stop.is_set() or files.inspect_file(entry.path) != entry:
        raise ValueError
    digest = hashlib.sha256()
    with entry.path.open("rb") as source:
        info = os.fstat(source.fileno())
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != entry.version:
            raise ValueError
        if target and not files._safe(target.parent):
            raise ValueError
        output = target.open("xb") if target else None
        try:
            count = 0
            while chunk := source.read(1024**2):
                count += len(chunk)
                if stop.is_set() or count > entry.version[2]:
                    raise ValueError
                digest.update(chunk)
                if output:
                    output.write(chunk)
        finally:
            if output:
                output.close()
    if count != entry.version[2] or files.inspect_file(entry.path) != entry:
        raise ValueError
    return digest.hexdigest()


def _manifest(tree: Tree, stop: threading.Event) -> str:
    return json.dumps(
        {
            "directories": [str(p) for p in tree.folders],
            "files": {
                str(f.path.relative_to(tree.root)): _stream(f, stop) for f in tree.items
            },
        },
        sort_keys=True,
    )


def execute(args: dict[str, Any], stop: threading.Event) -> str:
    tree, target = args["tree"], args["target"]
    created = False
    try:
        if stop.is_set() or os.path.lexists(target) or tree != _scan(tree.root):
            return "Files or destination changed. Nothing copied."
        restoring = "number" in args
        original = _manifest(tree, stop)
        if stop.is_set():
            return "Stopped before copying."
        if restoring:
            if _row(args["number"]) != args["row"] or original != args["row"][2]:
                return "Backup verification failed. Nothing restored."
        elif files._safe(target.parent.parent):
            target.parent.mkdir(exist_ok=True)
        if stop.is_set() or not files._safe(target.parent):
            raise ValueError
        target.mkdir()
        created = True
        for folder in tree.folders:
            if stop.is_set() or not files._safe((target / folder).parent):
                raise ValueError
            (target / folder).mkdir()
        for entry in tree.items:
            _stream(entry, stop, target / entry.path.relative_to(tree.root))
        if original != _manifest(_scan(target), stop) or _scan(tree.root) != tree:
            raise ValueError
        if restoring:
            return f"Verified restored copy in Documents/{target.name}."
        with _lock, db() as con:
            row = con.execute(
                "INSERT INTO folder_backups(source,version,manifest) VALUES(?,?,?)",
                (tree.root.name, args["version"], original),
            )
        return f"Verified backup {row.lastrowid} of {tree.root.name}."
    except (OSError, ValueError, sqlite3.Error):
        if created:
            return (
                f"Copy incomplete. Check {target.name} manually. Nothing overwritten."
            )
        return "Cannot verify the source or destination. Nothing copied."
