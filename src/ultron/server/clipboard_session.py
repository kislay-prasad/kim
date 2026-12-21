"""One explicitly confirmed, short clipboard collection in one Notepad editor."""

from __future__ import annotations

import re
import threading
import time

from ultron.server import (
    app_tracker,
    clipboard_history,
    clipboard_paste,
    voice_clipboard,
    voice_modes,
)
from ultron.server.ultron_safety import desktop_control_disabled

_START = re.compile(
    r"(?:start|enable|turn on) (?:my )?clipboard history in notepad", re.I
)
_lock = threading.Lock()
_active: tuple[str, threading.Event] | None = None


def _allowed(session: str) -> bool:
    return (
        not desktop_control_disabled()
        and voice_modes.allows(session, "read_clipboard")
        and app_tracker.desktop_active()
    )


def preview(text: str) -> dict | str | None:
    if not _START.fullmatch(text):
        return None
    try:
        if not app_tracker.desktop_active() or desktop_control_disabled():
            raise ValueError
        target = clipboard_paste._focus()
    except Exception:
        return "Focus a Windows Notepad editor on the unlocked desktop first."
    return {
        "action": "read_clipboard",
        "args": {"operation": "collect", "target": target},
        "confirm": (
            "Save up to five new text copies from this Notepad process "
            "while this editor stays focused for the "
            "next minute? Only copy non-sensitive text. Items stay in this "
            "conversation for ten minutes. Say stop clipboard history to end "
            "collection. Say confirm to start or cancel."
        ),
    }


def end(session: str) -> bool:
    with _lock:
        if _active and _active[0] == session:
            _active[1].set()
            return True
    return False


def status(session: str) -> str:
    with _lock:
        if _active and _active[0] == session and not _active[1].is_set():
            return "Notepad clipboard collection active. Say stop clipboard history."
    return "Clipboard collection is off in this conversation."


def _collect(
    session: str,
    target: clipboard_paste.Target,
    sequence: int,
    stop: threading.Event,
    started: float,
    wall: float,
) -> None:
    global _active

    def permitted() -> bool:
        return (
            not stop.is_set()
            and _allowed(session)
            and time.monotonic() - started < 60
            and 0 <= time.time() - wall < 60
            and not stop.is_set()
        )

    def current() -> bool:
        return permitted() and clipboard_paste._focus() == target and permitted()

    try:
        remaining = 5
        while remaining and not stop.wait(0.35) and current():
            updated = voice_clipboard._sequence()
            if not updated:
                return
            if updated == sequence:
                continue
            # Verify owner PID inside OpenClipboard, before requesting data.
            text = voice_clipboard._read(
                updated, owner_pid=target.window[1], permitted=permitted
            )
            if (
                not voice_clipboard._safe(text)
                or not voice_clipboard._retainable(text)
                or not current()
                or voice_clipboard._sequence() != updated
            ):
                return
            with _lock:
                if not permitted() or not clipboard_history.store(
                    session, text, voice_clipboard._category(text), stop
                ):
                    return
            sequence = updated
            remaining -= 1
    except Exception:
        # Protected clipboard formats, COM and process errors are private.
        return
    finally:
        with _lock:
            if _active == (session, stop):
                _active = None


def start(
    session: str,
    target: clipboard_paste.Target,
    turn: threading.Event,
    expires: float,
) -> str:
    global _active
    try:
        if (
            not session
            or turn.is_set()
            or not _allowed(session)
            or clipboard_paste._focus() != target
            or not (sequence := voice_clipboard._sequence())
        ):
            raise ValueError
    except Exception:
        return "Clipboard collection could not verify Notepad. Ask again."
    with _lock:
        if turn.is_set() or time.monotonic() >= expires or _active is not None:
            return "Stopped or another collection is active. Nothing started."
        stop = threading.Event()
        _active = (session, stop)
        try:
            threading.Thread(
                target=_collect,
                args=(session, target, sequence, stop, time.monotonic(), time.time()),
                daemon=True,
                name="kim-notepad-copies",
            ).start()
        except RuntimeError:
            _active = None
            return "Clipboard collection could not start."
    return (
        "Started one minute of Notepad collection. Keep this editor focused. "
        "Pause between copies. Say stop clipboard history to finish early."
    )
