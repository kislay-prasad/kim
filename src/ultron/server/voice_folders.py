"""One approved folder below a verified local Documents or Downloads root."""

from __future__ import annotations

import ctypes
import os
import re
import uuid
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


def requested(text: str) -> bool:
    return bool(_PREFIX.match(text))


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
    from ultron.server import voice_files

    match = _TARGET.fullmatch(label)
    if not match:
        return None
    name, root = match.groups()
    if (
        voice_files._DEVICE.fullmatch(name)
        or name.casefold() in voice_files._SKIP
        or voice_files._SECRET_FILE.search(name)
        or looks_secret(name)
    ):
        return None
    parent = _root(root)
    return parent / name if parent else None


def destination(label: str) -> Path | None:
    from ultron.server import voice_files

    target = _target(label)
    return target if target and voice_files.directory_id(target) else None


def prepare(text: str) -> str | dict:
    from ultron.server import voice_files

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
