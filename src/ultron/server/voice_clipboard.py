"""One-time Windows text read. No listener, history, persistence or model calls."""

from __future__ import annotations

import ctypes
import re
from ctypes import wintypes
from typing import Any

import psutil

from ultron.server.ultron_safety import looks_secret

_REQUEST = re.compile(
    r"(?:read|check|show)(?: me)? (?:my |the )?clipboard(?: aloud)?"
    r"|what(?:'s| is) (?:on|in) (?:my |the )?clipboard"
    r"|what did i (?:just )?copy",
    re.I,
)
_EXCLUDED = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "CanIncludeInClipboardHistory",
    "CanUploadToCloudClipboard",
    "Clipboard Viewer Ignore",
)
_SENSITIVE = re.compile(
    r"\b(?:password|passcode|secret|token|pin|otp|verification code|private key)\b"
    r"|\b\d{4,8}\b|\S{28,}|[\x00-\x08\x0b-\x1f\x7f]",
    re.I,
)


def requested(text: str) -> bool:
    return _REQUEST.fullmatch(text) is not None


def _sequence() -> int:
    return ctypes.windll.user32.GetClipboardSequenceNumber()


def preview(text: str) -> dict[str, Any] | str:
    if not requested(text):
        return "Only read clipboard text on a direct request."
    try:
        sequence = _sequence()
    except (AttributeError, OSError):
        sequence = 0
    if not sequence:
        return "Windows clipboard unavailable."
    return {
        "confirm": "Read the current clipboard text aloud once? "
        "Others may hear it. Say yes or cancel.",
        "action": "read_clipboard",
        "args": {"sequence": sequence},
    }


def _check_owner(user: Any) -> None:
    user.GetClipboardOwner.restype = wintypes.HWND
    window = user.GetClipboardOwner()
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    if not window or not user.GetWindowThreadProcessId(window, ctypes.byref(pid)):
        raise ValueError
    try:
        name = psutil.Process(pid.value).name().casefold()
    except psutil.Error as exc:
        raise ValueError from exc
    if not name or any(
        vendor in name
        for vendor in (
            "keepass",
            "bitwarden",
            "1password",
            "dashlane",
            "lastpass",
            "protonpass",
            "enpass",
            "nordpass",
        )
    ):
        raise ValueError


def _read(sequence: int) -> str:
    user = ctypes.windll.user32
    kernel = ctypes.windll.kernel32
    if not user.OpenClipboard(None):
        raise OSError
    try:
        if _sequence() != sequence:
            raise ValueError
        for name in _EXCLUDED:
            fmt = user.RegisterClipboardFormatW(name)
            if not fmt or user.IsClipboardFormatAvailable(fmt):
                raise ValueError
        _check_owner(user)
        user.GetClipboardData.restype = wintypes.HANDLE
        kernel.GlobalSize.argtypes = [wintypes.HANDLE]
        kernel.GlobalSize.restype = ctypes.c_size_t
        kernel.GlobalLock.argtypes = [wintypes.HANDLE]
        kernel.GlobalLock.restype = ctypes.c_void_p
        kernel.GlobalUnlock.argtypes = [wintypes.HANDLE]
        handle = user.GetClipboardData(13)  # CF_UNICODETEXT
        if not handle:
            raise ValueError
        size = kernel.GlobalSize(handle)
        if not 2 <= size <= 4096:
            raise ValueError
        address = kernel.GlobalLock(handle)
        if not address:
            raise OSError
        try:
            raw = ctypes.string_at(address, size)
        finally:
            kernel.GlobalUnlock(handle)
        if _sequence() != sequence:
            raise ValueError
        return raw[: size - size % 2].decode("utf-16-le").partition("\0")[0].strip()
    finally:
        user.CloseClipboard()


def execute(sequence: int) -> str:
    try:
        text = _read(sequence)
    except (OSError, ValueError, AttributeError):
        return "Clipboard changed, protected, unavailable or too large."
    if not text or len(text) > 500 or _SENSITIVE.search(text) or looks_secret(text):
        return "I cannot safely read that clipboard text aloud."
    return f"Clipboard text: {text}"
