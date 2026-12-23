"""Approved folder creation, rename and move inside local user folders."""

from __future__ import annotations

import ctypes
import os
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ultron.server import app_tracker
from ultron.server.ultron_safety import desktop_control_disabled, looks_secret

_IDS = {
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
}
_PREFIX = re.compile(r"(?:create|make) (?:a )?(?:new )?folder\b", re.I)
_NAME = r"([a-z0-9][a-z0-9 _-]{0,62}[a-z0-9]|[a-z0-9])"
_TARGET = re.compile(
    rf"folder (?:called |named )?{_NAME} in (?:my )?(documents|downloads)",
    re.I | re.ASCII,
)
_HELP = "Try create a folder named Travel in Documents. Use a short plain name."
_CHANGE = re.compile(r"(?:rename|move) (?:the |my )?folder\b", re.I)
_EXISTING = r"(?:the |my )?folder (?:called |named )?([\w -]{1,64}?) in (?:my )?(\w+)"
_RENAME = re.compile(rf"rename {_EXISTING} (?:to|as) {_NAME}", re.I | re.ASCII)
_MOVE = re.compile(rf"move {_EXISTING} to (?:my )?(\w+)", re.I | re.ASCII)
_CHANGE_HELP = (
    "Try rename folder Travel in Documents to Holiday, "
    "or move folder Travel in Documents to Downloads."
)


def requested(text: str) -> bool:
    return bool(_PREFIX.match(text) or _CHANGE.match(text))


def _plain(name: str) -> bool:
    """Accept a folder name only if it is safe to create or leave behind."""
    from ultron.server import voice_files

    return not (
        voice_files._DEVICE.fullmatch(name)
        or name.casefold() in voice_files._SKIP
        or voice_files._SECRET_FILE.search(name)
        or looks_secret(name)
    )


@dataclass(frozen=True)
class Folder:
    path: Path
    version: tuple[int, int]

    @property
    def label(self) -> str:
        from ultron.server import voice_files

        return str(self.path.relative_to(voice_files._HOME))


@dataclass(frozen=True)
class FolderChange:
    """One folder rename or move, shaped like a file change so undo is shared."""

    source: Folder
    target: Path
    parent_id: tuple[int, int]
    folder_scope: None = None

    def ready(self) -> bool:
        from ultron.server import voice_files

        return (
            voice_files.directory_id(self.source.path) == self.source.version
            and voice_files.directory_id(self.target.parent) == self.parent_id
            and not os.path.lexists(self.target)
        )

    def reversed(self, parent: tuple[int, int]) -> "FolderChange":
        moved = Folder(self.target, self.source.version)
        return FolderChange(moved, self.source.path, parent)

    def intact(self) -> bool:
        from ultron.server import voice_files

        return voice_files.directory_id(self.source.path) == self.source.version


def _existing(name: str, root: str) -> Folder | None:
    """Find one folder directly inside a user folder, ignoring letter case."""
    from ultron.server import voice_files

    parent = voice_files._folder(root)
    if parent is None or not _plain(name):
        return None
    try:
        found = [p for p in parent.iterdir() if p.name.casefold() == name.casefold()]
    except OSError:
        return None
    if len(found) != 1 or not (ident := voice_files.directory_id(found[0])):
        return None
    return Folder(found[0], ident)


def _change_preview(session: str, text: str) -> str | dict:
    from ultron.server import voice_files

    rename = _RENAME.fullmatch(text)
    match = rename or _MOVE.fullmatch(text)
    if not match:
        return _CHANGE_HELP
    source = _existing(match[1], match[2])
    if source is None:
        return "I couldn't find that folder, or it isn't safe to change."
    if rename:
        if not _plain(match[3]):
            return "Choose a short, non-sensitive folder name."
        target = source.path.with_name(match[3])
    else:
        destination = voice_files._folder(match[3])
        if destination is None or destination == source.path.parent:
            return "Choose a different user folder, such as Downloads."
        target = destination / source.path.name
    parent = voice_files.directory_id(target.parent)
    if not parent or os.path.lexists(target):
        return "That name is occupied. Nothing overwritten."
    try:
        count = sum(1 for _ in source.path.iterdir())
    except OSError:
        return "I couldn't read that folder."
    verb = "Rename" if rename else "Move"
    new = target.relative_to(voice_files._HOME)
    items = "1 item" if count == 1 else f"{count} items"
    with voice_files._lock:
        # Numbered file results may point inside this folder, so replace them.
        voice_files._recent[session] = (time.monotonic() + voice_files._TTL, [source])
    return {
        "confirm": (
            f"{verb} folder {source.label} to {new}? It holds {items}. "
            "Say yes or cancel."
        ),
        "action": "local_files",
        "args": {
            "session": session,
            "plan": (FolderChange(source, target, parent),),
            "undo": False,
            "selected": 1,
        },
    }


def _known(name: str) -> Path:
    # KF_FLAG_DONT_VERIFY avoids contacting a redirected network share.
    guid = uuid.UUID(_IDS[name.casefold()])
    folder_id = ctypes.create_string_buffer(guid.bytes_le)
    path = ctypes.c_wchar_p()
    shell = ctypes.WinDLL("shell32")
    release = ctypes.WinDLL("ole32").CoTaskMemFree
    release.argtypes = [ctypes.c_void_p]
    release.restype = None
    try:
        status = shell.SHGetKnownFolderPath(
            ctypes.byref(folder_id), 0x4000, None, ctypes.byref(path)
        )
        if status != 0 or not path.value:
            raise OSError
        result = Path(path.value)
        if (
            not result.is_absolute()
            or not re.fullmatch(r"[a-zA-Z]:", result.drive)
            or ctypes.WinDLL("kernel32").GetDriveTypeW(result.anchor) != 3
        ):
            raise OSError
        return result
    finally:
        if path:
            release(path)


def _root(name: str) -> Path | None:
    from ultron.server import voice_files

    try:
        if (
            desktop_control_disabled()
            or not app_tracker.desktop_active()
            or name.casefold() not in _IDS
            or _known(name) != voice_files._HOME / name.title()
        ):
            return None
        return voice_files._folder(name)
    except (AttributeError, OSError, ValueError):
        return None


def _target(label: str) -> Path | None:
    match = _TARGET.fullmatch(label)
    if not match:
        return None
    name, root = match.groups()
    if not _plain(name):
        return None
    parent = _root(root)
    return parent / name if parent else None


def destination(label: str) -> Path | None:
    from ultron.server import voice_files

    target = _target(label)
    return target if target and voice_files.directory_id(target) else None


def prepare(session: str, text: str) -> str | dict:
    from ultron.server import voice_files

    if _CHANGE.match(text):
        return _change_preview(session, text)
    label = _PREFIX.sub("folder", text, count=1)
    if not _TARGET.fullmatch(label):
        return _HELP
    path = _target(label)
    if path is None or not (parent := voice_files.directory_id(path.parent)):
        return "Use a safe name in local, unredirected Documents or Downloads."
    if os.path.lexists(path):
        return "That name is occupied. Nothing overwritten."
    return {
        "confirm": (
            f"Create one empty folder {path.relative_to(voice_files._HOME)}? "
            "No files will move. Say yes or cancel."
        ),
        "action": "local_files",
        "args": {"create_folder": label, "parent": parent},
    }


def create(label: str, parent: tuple[int, int], allowed: Callable[[], bool]) -> str:
    from ultron.server import voice_files

    with voice_files._batch_lock:
        path = _target(label)
        if (
            path is None
            or voice_files.directory_id(path.parent) != parent
            or not allowed()
        ):
            return "Folder or approval changed. Nothing created."
        try:
            path.mkdir(exist_ok=False, parents=False)
        except FileExistsError:
            return "That name is occupied. Nothing overwritten."
        except PermissionError:
            return "Access denied. Check folder permissions."
        except OSError:
            return "Could not create the folder. Check the destination before retrying."
        if (
            voice_files.directory_id(path.parent) != parent
            or not voice_files.directory_id(path)
            or not allowed()
        ):
            return "Check the destination. Folder creation could not be verified."
        return f"Created folder {path.relative_to(voice_files._HOME)}."
