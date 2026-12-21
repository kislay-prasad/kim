"""Approved Windows text reads and optional short-lived, local-only recall."""

from __future__ import annotations

import ctypes
import re
import threading
import unicodedata
from collections.abc import Callable
from ctypes import wintypes
from typing import Any

import psutil

from ultron.server import app_tracker, clipboard_history, voice_modes
from ultron.server.ultron_safety import desktop_control_disabled, looks_secret

_SAVE = re.compile(
    r"(?:save|keep) (?:my |the )?(?:current )?clipboard"
    r"(?: item| text)?(?: in history)?",
    re.I,
)
_CLEAR = re.compile(r"clear (?:my |the )?(?:saved )?clipboard history", re.I)
_FIND = re.compile(
    r"(?:search|find in) (?:my |the )?clipboard history(?: for)? (.+)", re.I
)
_BEFORE = re.compile(
    r"(?:read|recall|what was) (?:what i copied|the item|the text) before "
    r"(?:the |that )?(?:email )?(address|link|list)",
    re.I,
)
_PASTE = re.compile(
    r"paste (?:what i copied|the item|the text) before "
    r"(?:the |that )?(?:email )?(address|link|list)",
    re.I,
)
_HISTORY = (_SAVE, _CLEAR, _FIND, _BEFORE, _PASTE)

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
    return any(p.fullmatch(text) for p in (*_HISTORY, _REQUEST, _CATEGORY)) or (
        "clipboard history" in text.casefold()
    )


def _sequence() -> int:
    return ctypes.windll.user32.GetClipboardSequenceNumber()


def preview(text: str) -> dict[str, Any] | str:
    if not requested(text):
        return "Only read clipboard text on a direct request."
    from ultron.server import clipboard_session

    if collection := clipboard_session.preview(text):
        return collection
    if _CLEAR.fullmatch(text):
        return _preview(
            "clear", "Delete all clipboard items saved in this conversation?"
        )
    if desktop_control_disabled():
        return "Windows desktop access is disabled."
    if match := _PASTE.fullmatch(text):
        from ultron.server import voice_highlight

        try:
            window = voice_highlight._active()
        except (AttributeError, OSError):
            return "Focus an empty Windows Notepad editor first."
        key = match[1].casefold()
        return _preview(
            "review_paste",
            f"Read aloud the saved item before the {key} and check this Notepad "
            "editor? Pasting requires a second confirmation.",
            query=key,
            window=window,
        )
    if match := _BEFORE.fullmatch(text):
        key = match[1].casefold()
        return _preview(
            "before",
            f"Read aloud the saved item before the {key} in this conversation?",
            query=key,
        )
    if match := _FIND.fullmatch(text):
        query = match[1].strip().casefold()
        if not 2 <= len(query) <= 60 or not _safe(query):
            return "Use a short, non-sensitive search term."
        return _preview(
            "find",
            "Search saved clipboard items here and read one unique match aloud?",
            query=query,
        )
    if not any(p.fullmatch(text) for p in (_SAVE, _REQUEST, _CATEGORY)):
        return (
            "Say start clipboard history in Notepad, save my clipboard, "
            "search clipboard history for a word, or clear clipboard history."
        )
    try:
        sequence = _sequence()
    except (AttributeError, OSError):
        sequence = 0
    if not sequence:
        return "Windows clipboard unavailable."
    if _SAVE.fullmatch(text):
        return _preview(
            "save",
            "Keep this clipboard text in memory for ten minutes here? "
            "Only approve non-sensitive text.",
            sequence=sequence,
        )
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


def _preview(operation: str, prompt: str, **fields: Any) -> dict[str, Any]:
    return {
        "confirm": prompt + " Say yes or cancel.",
        "action": "read_clipboard",
        "args": {"operation": operation, **fields},
    }


def _check_owner(user: Any) -> int:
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
    return pid.value


def _read(
    sequence: int,
    *,
    owner_pid: int | None = None,
    permitted: Callable[[], bool] | None = None,
) -> str:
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
        actual = _check_owner(user)
        if owner_pid is not None and (
            actual != owner_pid or not permitted or not permitted()
        ):
            raise ValueError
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
        return "link"
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
        return "address"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) > 1 and all(re.match(r"(?:[-*•]|\d+[.)])\s+", s) for s in lines):
        return "list"
    return "text"


def _safe(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text)
    return not (
        not text
        or len(text) > 500
        or any(unicodedata.category(ch) == "Cf" for ch in text)
        or re.search(r"(?<!\d)\d(?:[\s-]?\d){3,7}(?!\d)", normalized)
        or re.search(r"https?://[^/?#\s]*@", normalized, re.I)
        or any(_SENSITIVE.search(s) or looks_secret(s) for s in (text, normalized))
    )


def _retainable(text: str) -> bool:
    """Be stricter for retention than for a one-time read."""
    value = unicodedata.normalize("NFKC", text)
    if re.search(
        r"\b(?:bearer|api[ _-]?key|login|credential|auth|recovery|seed|pwd)\b"
        r"|[?&#=]|\w{20,}|\d{3,}",
        value,
        re.I,
    ):
        return False
    if _category(value) in {"address", "link"}:
        return True
    # Reject opaque single values, embedded links and mixed letter/digit tokens.
    return (
        len(value.split()) >= 2
        and "://" not in value
        and all(
            not (any(c.isalpha() for c in word) and any(c.isdigit() for c in word))
            for word in value.split()
        )
    )


def execute(
    sequence: int = 0,
    *,
    operation: str = "aloud",
    query: str = "",
    session: str = "",
    stop: threading.Event | None = None,
) -> str:
    def allowed() -> bool:
        return (
            (stop is None or not stop.is_set())
            and not desktop_control_disabled()
            and (not session or voice_modes.allows(session, "read_clipboard"))
            and app_tracker.desktop_active()
        )

    if operation != "clear" and not allowed():
        return "Clipboard access unavailable. Check the active desktop and ask again."
    if operation in {"save", "clear", "find", "before"}:
        if not session or not isinstance(stop, threading.Event) or stop.is_set():
            return "No active approval."
        if operation == "clear":
            clipboard_history.clear(session)
            return "Cleared this conversation's saved clipboard items."
        if operation in {"find", "before"}:
            found = clipboard_history.recall(
                session, query, operation == "before", stop
            )
            if not found or not _safe(found) or not allowed():
                return "No unique, safe saved item found in this conversation."
            return "Saved clipboard text: " + found
    if (
        operation not in ("aloud", "category", "save")
        or not sequence
        or desktop_control_disabled()
    ):
        return "Please ask again to check the clipboard."
    try:
        text = _read(sequence)
    except (OSError, ValueError, AttributeError):
        return "Clipboard changed, protected, unavailable or too large."
    if not _safe(text) or not allowed():
        return "I cannot safely read that clipboard text aloud."
    if operation == "save" and stop is not None:
        if not _retainable(text):
            return "I cannot safely retain this clipboard item."
        if _sequence() != sequence or not allowed():
            return "Clipboard changed. Nothing saved."
        return clipboard_history.save(session, text, _category(text), stop)
    if operation == "category":
        label = {
            "link": "a web link",
            "address": "an email address",
            "list": "a list",
            "text": "plain text",
        }[_category(text)]
        return f"It looks like {label}."
    return f"Clipboard text: {text}"
