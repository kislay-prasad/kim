"""One approved accessibility lookup with a temporary non-activating outline."""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from typing import Any

from ultron.server.ultron_safety import looks_secret

TOOLS: list[dict[str, Any]] = []
NAMES = {"highlight_control"}
_REQUEST = re.compile(
    r"(?:highlight|show me where) (?:the )?(.+?) "
    r"(button|tab|menu item|checkbox)(?: is)?",
    re.I,
)
_TYPES = {
    "button": "ButtonControl",
    "tab": "TabItemControl",
    "menu item": "MenuItemControl",
    "checkbox": "CheckBoxControl",
}
Box = tuple[int, int, int, int]


def requested(text: str) -> bool:
    return bool(_REQUEST.fullmatch(text))


def _active() -> tuple[int, int]:
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    handle = user.GetForegroundWindow()
    pid = wintypes.DWORD()
    if not handle or not user.GetWindowThreadProcessId(handle, ctypes.byref(pid)):
        raise OSError
    return handle, pid.value


def run(name: str, args: dict[str, Any], said: str) -> str | dict[str, Any]:
    match = _REQUEST.fullmatch(said)
    if not match or len(match[1]) > 80 or looks_secret(match[1]):
        return "Try highlight the Save button."
    label, kind = match.groups()
    try:
        window = _active()
    except (AttributeError, OSError):
        return "No active Windows window available."
    return {
        "confirm": (
            f"Inspect controls in the current window and outline the {label} {kind} "
            "once without clicking? Keep that window active. Say yes or cancel."
        ),
        "action": "highlight_control",
        "args": {"window": window, "label": label, "kind": _TYPES[kind.lower()]},
    }


def _box(control: Any) -> Box:
    rect = control.BoundingRectangle
    return rect.left, rect.top, rect.right, rect.bottom


def _locate(auto: Any, handle: int, label: str, kind: str) -> Box | None:
    root = auto.ControlFromHandle(handle)
    bounds = _box(root)

    def matches(item: Any) -> bool:
        return (
            item.ControlTypeName == kind
            and not item.IsPassword
            and not item.IsOffscreen
            and item.IsEnabled
            and item.Name.strip().casefold() == label.casefold()
        )

    found = None
    started = time.monotonic()
    for index, (item, _) in enumerate(auto.WalkControl(root, maxDepth=25)):
        if index >= 1200 or time.monotonic() - started > 4:
            return None
        if not matches(item):
            continue
        left, top, right, bottom = _box(item)
        if not (
            bounds[0] <= left < right <= bounds[2]
            and bounds[1] <= top < bottom <= bounds[3]
        ):
            return None
        if found is not None:
            return None
        found = item, (left, top, right, bottom)
    if found is None or _box(root) != bounds:
        return None
    control, box = found
    if not matches(control) or _box(control) != box or time.monotonic() - started > 4:
        return None
    return box


def _edges(box: Box) -> list[Box]:
    x, y, right, bottom = box
    w, h = right - x, bottom - y
    return [
        (x - 4, y - 4, w + 8, 4),
        (x - 4, bottom, w + 8, 4),
        (x - 4, y, 4, h),
        (right, y, 4, h),
    ]


def _outline(window: tuple[int, int], box: Box) -> bool:
    # UI Automation gives physical coordinates. Use per-monitor v2 only while
    # drawing, then restore the caller's context even on partial creation.
    user = ctypes.WinDLL("user32")
    switch = user.SetThreadDpiAwarenessContext
    switch.argtypes = [ctypes.c_void_p]
    switch.restype = ctypes.c_void_p
    previous = switch(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    if not previous:
        return False
    try:
        drawn = _draw_edges(user, window, box)
    finally:
        restored = switch(previous)
    return bool(restored and drawn)


def _draw_edges(user: Any, window: tuple[int, int], box: Box) -> bool:
    create = user.CreateWindowExW
    create.restype = wintypes.HWND
    create.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        ctypes.c_void_p,
    ]
    user.DestroyWindow.argtypes = [wintypes.HWND]
    user.UpdateWindow.argtypes = [wintypes.HWND]
    user.SetLayeredWindowAttributes.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        wintypes.BYTE,
        wintypes.DWORD,
    ]
    handles = []
    try:
        for x, y, w, h in _edges(box):
            # Layered, transparent to input, topmost and never activated.
            # STATIC white rectangles sit outside the control, leaving it exposed.
            hwnd = create(
                0x080800A8,
                "STATIC",
                None,
                0x90000006,
                x,
                y,
                w,
                h,
                None,
                None,
                None,
                None,
            )
            if not hwnd:
                return False
            handles.append(hwnd)
            if not user.SetLayeredWindowAttributes(hwnd, 0, 255, 2):
                return False
            user.UpdateWindow(hwnd)
        for _ in range(30):
            if _active() != window:
                return False
            time.sleep(0.05)
        return True
    finally:
        for handle in handles:
            user.DestroyWindow(handle)


def execute(action: str, args: dict[str, Any]) -> str:
    if action != "highlight_control" or _active() != args["window"]:
        return "The active window changed. Ask again."
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        box = _locate(auto, args["window"][0], args["label"], args["kind"])
    if not box:
        return "I could not identify one visible matching control. Nothing highlighted."
    if _active() != args["window"] or not _outline(args["window"], box):
        return "The window changed or Windows could not draw the outline."
    return "Outlined the control briefly. No click was sent."
