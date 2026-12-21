"""Focus or arrange exact, visible app windows after voice approval."""

from __future__ import annotations

import ctypes
import re
import threading
from ctypes import wintypes
from dataclasses import dataclass
from typing import Any

import psutil

from ultron.server import app_tracker, display_layout

TOOLS: list[dict[str, Any]] = []
NAMES = {"window_layout"}
_FOCUS = re.compile(r"(?:focus|switch to) ([\w .+-]{1,60})", re.I)
_PAIR = re.compile(
    r"(?:put|place) ([\w .+-]{1,60}?) on (?:the )?left and "
    r"([\w .+-]{1,60}?) on (?:the )?right",
    re.I,
)
_ON_DISPLAY = re.compile(
    _PAIR.pattern + r" on (?:my |the )?(?:(?:display|monitor|screen) (\w+)"
    r"|(primary|other|secondary|second) (?:display|monitor|screen))",
    re.I,
)
Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int
    created: float
    exe: str


def requested(text: str) -> bool:
    return bool(
        _PAIR.fullmatch(text)
        or _FOCUS.fullmatch(text)
        or _ON_DISPLAY.fullmatch(text)
        or _PAIR.match(text)
    )


def executable(label: str) -> str | None:
    from ultron.server.pc_control import _ALIASES

    key = label.casefold().strip()
    extra = {
        "claude desktop": "claude",
        "spotify": "spotify",
        "whatsapp": "whatsapp",
        "terminal": "windowsterminal",
    }
    if key in extra:
        return extra[key]
    if key in _ALIASES:
        return _ALIASES[key]
    return next(
        (exe for exe, title in app_tracker._NAMES.items() if title.casefold() == key),
        None,
    )


def _user() -> Any:
    user = ctypes.WinDLL("user32")
    user.GetWindow.restype = wintypes.HWND
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    return user


def _identity(user: Any, handle: int) -> Window | None:
    hwnd = wintypes.HWND(handle)
    pid = wintypes.DWORD()
    if (
        not user.IsWindowVisible(hwnd)
        or user.GetWindow(hwnd, 4)
        or not user.GetWindowTextLengthW(hwnd)
        or not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    ):
        return None
    try:
        process = psutil.Process(pid.value)
        return Window(
            handle,
            pid.value,
            process.create_time(),
            process.name().casefold().removesuffix(".exe"),
        )
    except (psutil.Error, ValueError):
        return None


def inventory() -> list[Window]:
    user = _user()
    windows = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def collect(handle: int, _data: int) -> bool:
        if window := _identity(user, handle):
            windows.append(window)
        return True

    if not user.EnumWindows(collect, 0):
        raise OSError
    return windows


def resolve(names: tuple[str, ...]) -> tuple[Window, ...] | None:
    items = inventory()
    selected = []
    for name in names:
        exe = executable(name)
        candidates = [item for item in items if item.exe == exe]
        if len(candidates) != 1 or candidates[0] in selected:
            return None
        selected.append(candidates[0])
    return tuple(selected)


def halves() -> tuple[Box, Box]:
    rect = wintypes.RECT()
    if not _user().SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
        raise OSError
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 2 or height < 1:
        raise ValueError
    mid = width // 2
    return (
        (rect.left, rect.top, mid, height),
        (rect.left + mid, rect.top, width - mid, height),
    )


def _change(item: Window, box: Box | None) -> bool:
    user = _user()
    hwnd = wintypes.HWND(item.hwnd)
    if _identity(user, item.hwnd) != item:
        return False
    if user.IsIconic(hwnd) or (box and user.IsZoomed(hwnd)):
        user.ShowWindow(hwnd, 9)
    if not box:
        return bool(
            user.SetForegroundWindow(hwnd) and user.GetForegroundWindow() == item.hwnd
        )
    # Preserve z-order and foreground focus.
    if not user.SetWindowPos(hwnd, None, *box, 0x14):
        return False
    rect = wintypes.RECT()
    if not user.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    return (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top) == box


def run(name: str, args: dict[str, Any], said: str) -> str | dict[str, Any]:
    if not app_tracker.desktop_active():
        return "Unlock this desktop before arranging windows."
    explicit = _ON_DISPLAY.fullmatch(said)
    match = explicit or _PAIR.fullmatch(said) or _FOCUS.fullmatch(said)
    if not match:
        return "Ask directly to focus or arrange open apps."
    names = match.groups()[:2]
    plan: dict[str, Any] = {}
    destination = "primary display"
    if explicit:
        label = (explicit[3] or explicit[4]).casefold()
        display = display_layout.select(label)
        if not display:
            return "Choose a unique connected display by number. No windows moved."
        plan.update(display=display, label=label)
        destination = (
            f"display {display.number}, "
            f"{display.area[2]} by {display.area[3]} usable pixels"
        )
    windows = resolve(names)
    if not windows:
        return "Open one window per named app. I need a unique exact match."
    boxes = display.halves() if explicit else halves() if len(names) == 2 else (None,)
    question = (
        f"Put {names[0]} on the left and {names[1]} on the right, {destination}?"
        if len(names) == 2
        else f"Bring {names[0]} to the foreground?"
    )
    return {
        "confirm": question + " Say yes or cancel.",
        "action": "window_layout",
        "args": {"names": names, "windows": windows, "boxes": boxes, **plan},
    }


def execute(action: str, args: dict[str, Any]) -> str:
    names, windows, boxes = args["names"], args["windows"], args["boxes"]
    stop: threading.Event = args["stop"]
    allowed = args["allowed"]

    def valid() -> bool:
        if stop.is_set() or not allowed() or not app_tracker.desktop_active():
            return False
        try:
            if resolve(names) != windows:
                return False
            if "display" in args:
                current = display_layout.select(args["label"])
                return (
                    current is not None
                    and current == args["display"]
                    and current.halves() == boxes
                )
            return boxes == (halves() if len(names) == 2 else (None,))
        except (OSError, ValueError):
            return False

    if action != "window_layout" or not valid():
        return "The windows, display or permission changed. Review again."
    for i, (window, box) in enumerate(zip(windows, boxes, strict=True)):
        try:
            if (
                (i and not valid())
                or stop.is_set()
                or not allowed()
                or not _change(window, box)
                or not valid()
            ):
                return f"Stopped. Verified {i} of {len(names)} window changes."
        except OSError:
            return f"Stopped. Verified {i} of {len(names)} window changes."
    return "Windows arranged." if len(names) == 2 else "Window focused."
