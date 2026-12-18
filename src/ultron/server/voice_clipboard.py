"""One-time Windows text read. No listener, history, persistence or model calls."""

from __future__ import annotations

import ctypes
import re
import unicodedata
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
_CATEGORY = re.compile(
    r"classify (?:my |the )?clipboard(?: text)?"
    r"|what (?:kind|type) of text did i (?:just )?copy",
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
    return bool(_REQUEST.fullmatch(text) or _CATEGORY.fullmatch(text))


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
    category = bool(_CATEGORY.fullmatch(text))
    return {
        "confirm": (
            "Check the clipboard once and say only its text type? Say yes or cancel."
            if category
            else "Read the current clipboard text aloud once? "
            "Others may hear it. Say yes or cancel."
        ),
        "action": "read_clipboard",
        "args": {
            "sequence": sequence,
            "operation": "category" if category else "aloud",
        },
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


def _category(text: str) -> str:
    """Return fixed labels only. Do not open URLs, paths or applications."""
    if re.fullmatch(r"https?://[^\s/?#@]+(?:[/?#]\S*)?", text, re.I):
        return "It looks like a web link."
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
        return "It looks like an email address."
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) > 1 and all(re.match(r"(?:[-*•]|\d+[.)])\s+", s) for s in lines):
        return "It looks like a list."
    return "It looks like plain text."


def execute(sequence: int, *, operation: str = "aloud") -> str:
    if operation not in ("aloud", "category"):
        return "Please ask again to check the clipboard."
    try:
        text = _read(sequence)
    except (OSError, ValueError, AttributeError):
        return "Clipboard changed, protected, unavailable or too large."
    normalized = unicodedata.normalize("NFKC", text)
    if (
        not text
        or len(text) > 500
        or any(unicodedata.category(ch) == "Cf" for ch in text)
        or re.search(r"(?<!\d)\d(?:[\s-]?\d){3,7}(?!\d)", normalized)
        or re.search(r"https?://[^/?#\s]*@", normalized, re.I)
        or any(_SENSITIVE.search(s) or looks_secret(s) for s in (text, normalized))
    ):
        return "I cannot safely read that clipboard text aloud."
    if operation == "category":
        return _category(text)
    return f"Clipboard text: {text}"
