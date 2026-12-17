"""Opt-in Windows foreground totals. Never read titles, files or browser tabs."""

from __future__ import annotations

import logging
import re
import sys
import threading
import time
from datetime import date, timedelta
from typing import Any

from ultron.server.ultron_safety import _lock, db

logger = logging.getLogger(__name__)


INTERVAL_S = 5
IDLE_LIMIT_S = 120

# Friendly names for common executables; anything else is title-cased.
_NAMES = {
    "msedge": "Microsoft Edge",
    "chrome": "Google Chrome",
    "firefox": "Firefox",
    "brave": "Brave",
    "code": "VS Code",
    "cursor": "Cursor",
    "devenv": "Visual Studio",
    "idea64": "IntelliJ IDEA",
    "pycharm64": "PyCharm",
    "windowsterminal": "Windows Terminal",
    "cmd": "Command Prompt",
    "powershell": "PowerShell",
    "pwsh": "PowerShell",
    "explorer": "File Explorer",
    "claude": "Claude",
    "winword": "Word",
    "excel": "Excel",
    "powerpnt": "PowerPoint",
    "outlook": "Outlook",
    "olk": "Outlook",
    "onenote": "OneNote",
    "teams": "Microsoft Teams",
    "ms-teams": "Microsoft Teams",
    "telegram": "Telegram",
    "whatsapp": "WhatsApp",
    "spotify": "Spotify",
    "vlc": "VLC",
    "notepad": "Notepad",
    "unity": "Unity",
    "slack": "Slack",
    "discord": "Discord",
    "zoom": "Zoom",
    "obs64": "OBS Studio",
    "photoshop": "Photoshop",
    "afterfx": "After Effects",
    "premiere": "Premiere Pro",
}
_EXCLUDED = {"msedge", "chrome", "firefox", "brave"}
_started = False
_enabled = False
_revision = 0
_current = ""
_RETENTION = 7
_CONTROL = re.compile(
    r"(enable|start|resume|pause|stop|disable) (?:my )?(?:app |activity )tracking",
    re.I,
)
_RECALL = re.compile(
    r"(?:what was i working on|what apps did i use|show my activity) (today|yesterday)",
    re.I,
)
_STATUS = re.compile(r"(?:is activity tracking on|activity tracking status)", re.I)


def requested(text: str) -> bool:
    return bool(
        _CONTROL.fullmatch(text) or _RECALL.fullmatch(text) or _STATUS.fullmatch(text)
    )


def _allowed(exe: str) -> str | None:
    key = exe.casefold().removesuffix(".exe")
    return None if key in _EXCLUDED else _NAMES.get(key)


def _foreground_app() -> str | None:
    """Friendly name of the foreground app, or None if idle/locked/unknown."""
    import ctypes
    import ctypes.wintypes as w

    import psutil

    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]

    info = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    elapsed = (kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
    if elapsed >= IDLE_LIMIT_S * 1000:
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        exe = psutil.Process(pid.value).name()
    except (psutil.Error, ValueError):
        return None
    return _allowed(exe)


def _prune(con: Any, today: date) -> None:
    oldest = today - timedelta(days=_RETENTION - 1)
    con.execute(
        "DELETE FROM activity_totals WHERE day < ? OR day > ?",
        (oldest.isoformat(), today.isoformat()),
    )


def _sample(today: date) -> None:
    global _current
    with _lock:
        if not _enabled:
            return
        revision = _revision
    app = _foreground_app()
    with _lock:
        if not _enabled or _revision != revision:
            return
        _current = app or ""
        if app:
            with db() as con:
                con.execute(
                    "INSERT INTO activity_totals VALUES (?,?,?) "
                    "ON CONFLICT(day,app) DO UPDATE SET seconds=seconds+excluded.seconds",
                    (today.isoformat(), app, INTERVAL_S),
                )


def _loop() -> None:
    last = None
    while True:
        try:
            today = date.today()
            if today != last:
                with _lock, db() as con:
                    _prune(con, today)
                last = today
            _sample(today)
        except Exception:
            logger.debug("Activity sample unavailable")
        time.sleep(INTERVAL_S)


def start() -> None:
    """Start retention maintenance. Sampling stays off until approved."""
    global _started
    with _lock:
        if _started or sys.platform != "win32":
            return
        threading.Thread(target=_loop, name="kim-activity", daemon=True).start()
        _started = True


def usage(day: str = "today", top: int = 10) -> dict[str, Any]:
    today = date.today()
    requested_day = {"today": today, "yesterday": today - timedelta(days=1)}.get(
        day.casefold()
    )
    if requested_day is None:
        requested_day = date.fromisoformat(day)
    with _lock, db() as con:
        _prune(con, today)
        rows = con.execute(
            "SELECT app,seconds FROM activity_totals WHERE day=? ORDER BY seconds DESC,app",
            (requested_day.isoformat(),),
        ).fetchall()
        return {
            "day": requested_day.isoformat(),
            "total_minutes": round(sum(seconds for _, seconds in rows) / 60, 1),
            "apps": [
                {"app": app, "minutes": round(seconds / 60, 1)}
                for app, seconds in rows[: max(1, min(top, 30))]
            ],
            "current_app": _current if _enabled and requested_day == today else None,
            "enabled": _enabled,
        }


def prepare(text: str) -> str | dict[str, Any]:
    if _STATUS.fullmatch(text):
        return "Activity tracking is on." if _enabled else "Activity tracking is off."
    if match := _RECALL.fullmatch(text):
        day = match[1].lower()
        return {
            "confirm": f"Read local app totals for {day} aloud? Say yes or cancel.",
            "action": "local_activity",
            "args": {"day": day, "date": date.today().isoformat()},
        }
    control = _CONTROL.fullmatch(text)
    if not control or sys.platform != "win32":
        return "Activity tracking requires Windows."
    enable = control[1].casefold() in {"enable", "start", "resume"}
    with _lock:
        if _enabled == enable:
            return "Tracking is already on." if enable else "Tracking is already off."
        revision = _revision
    prompt = (
        "Track known foreground app names and time until paused or KIM restarts? "
        "Keep local daily totals for seven days. Browsers and titles are excluded."
        if enable
        else "Pause app tracking? Existing totals expire after seven days."
    )
    return {
        "confirm": prompt + " Say yes or cancel.",
        "action": "local_activity",
        "args": {"enabled": enable, "revision": revision},
    }


def execute(args: dict[str, Any]) -> str:
    global _enabled, _revision, _current
    if "day" in args:
        if date.today().isoformat() != args["date"]:
            return "The date changed. Ask again."
        data = usage(args["day"], 5)
        if not data["apps"]:
            return f"No recorded app activity for {args['day']}."
        details = ". ".join(
            f"{row['app']}, {row['minutes']} minutes" for row in data["apps"]
        )
        return (
            f"Estimated foreground time {args['day']}, {data['total_minutes']} minutes. "
            f"Top apps: {details}. I did not record specific tasks."
        )
    with _lock:
        if sys.platform != "win32" or args["revision"] != _revision:
            return "Tracking settings changed. Ask again."
        _enabled = args["enabled"]
        _revision += 1
        _current = ""
        return (
            "Tracking enabled until pause or restart."
            if _enabled
            else "Tracking paused."
        )
