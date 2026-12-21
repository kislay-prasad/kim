"""Paste one reviewed clip into the empty, focused editor of Windows Notepad."""

from __future__ import annotations

import ctypes
import os
import re
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import psutil

from ultron.server import (
    app_tracker,
    clipboard_history,
    voice_clipboard,
    voice_highlight,
)
from ultron.server.ultron_safety import desktop_control_disabled


@dataclass(frozen=True)
class Target:
    window: tuple[int, int]
    handle: int
    runtime_id: tuple[int, ...]
    process_start: float


def _notepad(exe: Path) -> bool:
    windows = Path(os.environ["SystemRoot"])
    if exe in (windows / "notepad.exe", windows / "System32" / "notepad.exe"):
        return True
    apps = Path(os.environ["ProgramFiles"]) / "WindowsApps"
    return (
        exe.parent.parent.parent == apps
        and exe.parent.name.casefold() == "notepad"
        and exe.name.casefold() == "notepad.exe"
        and bool(
            re.fullmatch(
                r"Microsoft\.WindowsNotepad_[\w.]+__8wekyb3d8bbwe",
                exe.parent.parent.name,
                re.I,
            )
        )
    )


def _message(handle: int, msg: int, wparam: int = 0, pointer: int = 0) -> int:
    send = ctypes.WinDLL("user32").SendMessageTimeoutW
    send.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    send.restype = wintypes.LPARAM
    result = ctypes.c_size_t()
    # Abort on a hung or disappearing target. Never retry a timed-out write.
    if not send(handle, msg, wparam, pointer, 0x22, 750, ctypes.byref(result)):
        raise OSError
    return result.value


def _focus() -> Target:
    import uiautomation as auto

    window = voice_highlight._active()
    process = psutil.Process(window[1])
    if not _notepad(Path(process.exe())):
        raise ValueError
    with auto.UIAutomationInitializerInThread():
        item = auto.GetFocusedControl()
        if (
            not item
            or not item.HasKeyboardFocus
            or item.IsPassword
            or item.IsOffscreen
            or not item.IsEnabled
            or item.ProcessId != window[1]
        ):
            raise ValueError
        handle = item.NativeWindowHandle
        identity = tuple(item.GetRuntimeId())
    user = ctypes.WinDLL("user32")
    hwnd = wintypes.HWND(handle)
    user.GetAncestor.restype = wintypes.HWND
    pid = wintypes.DWORD()
    name = ctypes.create_unicode_buffer(64)
    if (
        not handle
        or not identity
        or not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        or pid.value != window[1]
        or user.GetAncestor(hwnd, 2) != window[0]
        or not user.GetClassNameW(hwnd, name, len(name))
        or name.value.casefold() not in {"edit", "richeditd2dpt"}
        or not user.IsWindowEnabled(hwnd)
        or not user.IsWindowVisible(hwnd)
        or not (style := user.GetWindowLongW(hwnd, -16))
        or style & (0x20 | 0x800)
        or _message(handle, 0xD2)
        or voice_highlight._active() != window
    ):
        raise ValueError
    return Target(window, handle, identity, process.create_time())


def _empty_target() -> Target:
    target = _focus()
    # Both the current selection and text length must be zero.
    if _message(target.handle, 0xB0) or _message(target.handle, 0xE):
        raise ValueError
    return target


def _insert(target: Target, text: str) -> bool:
    # EM_REPLACESEL keeps native undo and avoids global key or clipboard changes.
    buf = ctypes.create_unicode_buffer(text)
    _message(target.handle, 0xC2, 1, ctypes.addressof(buf))
    if _focus() != target:
        return False
    check = ctypes.create_unicode_buffer(len(buf) + 1)
    count = _message(target.handle, 0xD, len(check), ctypes.addressof(check))
    return count == len(buf) - 1 and check.value == text


def _clip(
    session: str, key: str, stop: threading.Event
) -> clipboard_history.Entry | None:
    item = clipboard_history.select(session, key, True, stop)
    if (
        item
        and item.text.isprintable()
        and voice_clipboard._safe(item.text)
        and voice_clipboard._retainable(item.text)
    ):
        return item
    return None


def review(
    session: str, args: dict[str, Any], stop: threading.Event
) -> str | tuple[str, dict]:
    if stop.is_set() or desktop_control_disabled() or not app_tracker.desktop_active():
        return "Paste review unavailable. Check the active desktop."
    key = args["query"]
    item = _clip(session, key, stop)
    if item is None:
        return "No unique safe saved item. Nothing pasted."
    try:
        target = _empty_target()
    except Exception:
        return "Focus an empty Windows Notepad editor and ask again."
    if (
        target.window != args["window"]
        or not app_tracker.desktop_active()
        or _clip(session, key, stop) is not item
    ):
        return "Window or item changed. Ask again."
    return (
        f"Saved text reads: {item.text}. End of text. Insert into the empty Notepad "
        "editor now? Say confirm or cancel.",
        {
            "operation": "paste",
            "query": key,
            "item_id": item.identity,
            "target": target,
        },
    )


def paste(
    session: str,
    args: dict[str, Any],
    stop: threading.Event,
    allowed: Callable[[], bool],
) -> str:
    target = args["target"]
    try:
        if (
            not allowed()
            or not app_tracker.desktop_active()
            or _empty_target() != target
        ):
            return "Paste target changed or unavailable. Nothing pasted."
        item = _clip(session, args["query"], stop)
        if (
            not item
            or item.identity is not args["item_id"]
            or not app_tracker.desktop_active()
            or not allowed()
            or time.monotonic() >= item.expires
            or stop.is_set()
        ):
            return "Paste approval or item expired. Nothing pasted."
    except Exception:
        return "Could not verify the paste target. Nothing pasted."
    try:
        if _insert(target, item.text):
            return "Verified the pasted text in Notepad."
    except Exception:
        pass
    return "Could not verify the paste. Check Notepad before trying again."
