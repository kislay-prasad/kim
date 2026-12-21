"""Ask a reviewed foreground window to close once. Never dismiss save prompts."""

from __future__ import annotations

import re
import threading
from ctypes import wintypes
from typing import Any, Callable

import psutil

from ultron.server import app_tracker, window_layout
from ultron.server.ultron_safety import desktop_control_disabled

_REQUEST = re.compile(
    r"(?:(?:could|can|would) you )?(?:close|quit|exit) (?:the )?"
    r"([\w .+-]{1,60}?)(?: window)?(?: please)?",
    re.I,
)
_GUARD = re.compile(
    r"(?:(?:could|can|would) you )?(?:(?:force )?(?:close|quit|exit)|kill|end task)\b",
    re.I,
)
_UNSAFE = {
    "cmd",
    "windowsterminal",
    "powershell",
    "pwsh",
    "control",
    "taskmgr",
    "ms-settings:",
    "kim",
    "wsl",
}


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def _target(label: str) -> window_layout.Window | None:
    from ultron.server.pc_control import _PROTECTED

    exe = window_layout.executable(label)
    if (
        not exe
        or exe in _PROTECTED
        or exe in _UNSAFE
        or desktop_control_disabled()
        or not app_tracker.desktop_active()
    ):
        return None
    windows = window_layout.resolve((label,))
    if not windows:
        return None
    item = windows[0]
    user = window_layout._user()
    user.GetLastActivePopup.restype = wintypes.HWND
    hwnd = wintypes.HWND(item.hwnd)
    owner = psutil.Process(item.pid).username()
    if (
        item.exe != exe
        or not owner
        or owner.casefold() != psutil.Process().username().casefold()
        or not user.IsWindowEnabled(hwnd)
        or user.GetLastActivePopup(hwnd) != item.hwnd
        or user.GetForegroundWindow() != item.hwnd
        or window_layout._identity(user, item.hwnd) != item
    ):
        return None
    return item


def preview(text: str) -> dict[str, Any] | str:
    match = _REQUEST.fullmatch(text)
    if not match:
        return "Name one supported foreground app. I cannot force an app to quit."
    label = match[1].strip()
    try:
        target = _target(label)
    except (OSError, AttributeError, ValueError, psutil.Error):
        target = None
    if target is None:
        return "Focus one supported app window and finish any open dialog first."
    return {
        "action": "close_app",
        "confirm": (
            f"Ask the foreground {label} window to close? "
            "This may close its tabs. Save your work first. "
            "You handle any save prompt. Say confirm or cancel."
        ),
        "args": {"label": label, "target": target},
    }


def execute(
    label: str,
    target: window_layout.Window,
    stop: threading.Event,
    allowed: Callable[[], bool],
) -> str:
    try:
        if (
            not isinstance(target, window_layout.Window)
            or stop.is_set()
            or not allowed()
            or _target(label) != target
        ):
            return "The window or approval changed. Nothing sent."
        user = window_layout._user()
        hwnd = wintypes.HWND(target.hwnd)
        if (
            not app_tracker.desktop_active()
            or not allowed()
            or stop.is_set()
            or user.GetForegroundWindow() != target.hwnd
            or not user.IsWindowEnabled(hwnd)
        ):
            return "The active window changed. Nothing sent."
        if not user.PostMessageW(hwnd, 0x0010, 0, 0):  # WM_CLOSE
            return "Windows refused the close request."
    except (OSError, AttributeError, ValueError, psutil.Error):
        return "Could not verify the window or request. Check the app."
    try:
        for _ in range(10):
            if stop.wait(0.1) or not allowed() or not app_tracker.desktop_active():
                break
            if not user.IsWindow(hwnd):
                return "The reviewed window closed."
            if (
                not user.IsWindowEnabled(hwnd)
                or user.GetForegroundWindow() != target.hwnd
            ):
                break
    except (OSError, AttributeError, ValueError):
        pass
    return "Close requested. Check the app and handle any save prompt yourself."
