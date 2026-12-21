"""Identify a reviewed Windows monitor and its usable area, excluding taskbars."""

from __future__ import annotations

import ctypes
import re
from ctypes import wintypes
from dataclasses import dataclass

Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Display:
    handle: int
    number: int
    primary: bool
    area: Box

    def halves(self) -> tuple[Box, Box]:
        left, top, width, height = self.area
        if width < 2 or height < 1:
            raise ValueError
        mid = width // 2
        return (left, top, mid, height), (left + mid, top, width - mid, height)


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("bounds", wintypes.RECT),
        ("work", wintypes.RECT),
        ("flags", wintypes.DWORD),
        ("device", wintypes.WCHAR * 32),
    ]


def displays() -> list[Display]:
    user = ctypes.WinDLL("user32")
    items: list[Display] = []

    @ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HANDLE,
        wintypes.HDC,
        ctypes.POINTER(wintypes.RECT),
        wintypes.LPARAM,
    )
    def collect(handle, _dc, _rect, _data):
        info = _MonitorInfo()
        info.size = ctypes.sizeof(info)
        if not user.GetMonitorInfoW(wintypes.HANDLE(handle), ctypes.byref(info)):
            return False
        match = re.fullmatch(r"\\\\\.\\DISPLAY([1-9][0-9]*)", info.device, re.I)
        if not match:
            return False
        work = info.work
        area = (work.left, work.top, work.right - work.left, work.bottom - work.top)
        if area[2] < 2 or area[3] < 1:
            return False
        items.append(Display(handle, int(match[1]), bool(info.flags & 1), area))
        return True

    if not user.EnumDisplayMonitors(None, None, collect, 0):
        raise OSError
    return items


def select(label: str) -> Display | None:
    labels = {"one": 1, "two": 2, "three": 3, "four": 4}
    try:
        items = displays()
    except (OSError, AttributeError):
        return None
    if label in {"other", "second", "secondary"}:
        matches = [d for d in items if not d.primary]
    elif label == "primary":
        matches = [d for d in items if d.primary]
    else:
        number = (
            int(label) if re.fullmatch(r"[1-9][0-9]?", label) else labels.get(label)
        )
        matches = [d for d in items if d.number == number]
    return matches[0] if len(matches) == 1 else None
