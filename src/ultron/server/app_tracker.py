"""Opt-in Windows foreground totals. Never read titles, files or browser tabs."""

from __future__ import annotations

import hashlib
import logging
import re
import sys
import threading
import time
from datetime import date, datetime, timedelta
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
_breaks = False
_last_sample = 0.0
_focus_seconds = 0
_BREAK_CONTROL = re.compile(
    r"(enable|start|stop|disable|pause) (?:my )?break suggestions", re.I
)
_FOCUS_APPS = {"VS Code", "Visual Studio", "Excel", "Word", "PowerPoint", "PyCharm"}
_CONTROL = re.compile(
    r"(enable|start|resume|pause|stop|disable) (?:my )?(?:app |activity )tracking",
    re.I,
)
_RECALL = re.compile(
    r"(?:what was i working on|what apps did i use|show my activity) (today|yesterday)",
    re.I,
)
_CLEAR = re.compile(r"(?:clear|delete) (?:my )?(?:app )?activity history\b", re.I)
_STATUS = re.compile(r"(?:is activity tracking on|activity tracking status)", re.I)


def requested(text: str) -> bool:
    return bool(
        _CLEAR.match(text)
        or _BREAK_CONTROL.fullmatch(text)
        or _CONTROL.fullmatch(text)
        or _RECALL.fullmatch(text)
        or _STATUS.fullmatch(text)
    )


def _allowed(exe: str) -> str | None:
    key = exe.casefold().removesuffix(".exe")
    return None if key in _EXCLUDED else _NAMES.get(key)


def _input_ready(user32: Any, kernel32: Any) -> bool:
    """Check recent input on the calling thread's desktop without inspecting apps."""
    import ctypes
    import ctypes.wintypes as w

    # HWND and HDESK are pointer-sized on both Windows x64 and ARM64.
    user32.GetThreadDesktop.argtypes = [w.DWORD]
    user32.GetThreadDesktop.restype = w.HANDLE
    user32.GetUserObjectInformationW.argtypes = [
        w.HANDLE,
        ctypes.c_int,
        w.LPVOID,
        w.DWORD,
        ctypes.POINTER(w.DWORD),
    ]
    desktop = user32.GetThreadDesktop(kernel32.GetCurrentThreadId())

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]

    info = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return False
    elapsed = (kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
    if elapsed >= IDLE_LIMIT_S * 1000:
        return False
    # UOI_IO checks the thread desktop without opening or switching desktops.
    active = w.BOOL()
    needed = w.DWORD()
    return bool(
        desktop
        and user32.GetUserObjectInformationW(
            desktop,
            6,
            ctypes.byref(active),
            ctypes.sizeof(active),
            ctypes.byref(needed),
        )
        and active.value
    )


def desktop_active() -> bool:
    """Fail closed if Windows cannot establish recent input on this desktop."""
    import ctypes

    try:
        return _input_ready(ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"))
    except (AttributeError, OSError, ctypes.ArgumentError):
        return False


def _foreground_app() -> str | None:
    """Friendly name of the foreground app, or None if idle/locked/unknown."""
    import ctypes
    import ctypes.wintypes as w

    import psutil

    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user32.GetForegroundWindow.restype = w.HWND
    user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    if not _input_ready(user32, kernel32):
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = w.DWORD()
    if not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or not pid.value:
        return None
    try:
        exe = psutil.Process(pid.value).name()
    except (psutil.Error, ValueError):
        return None
    if user32.GetForegroundWindow() != hwnd or not _input_ready(user32, kernel32):
        return None
    return _allowed(exe)


def _prune(con: Any, today: date) -> None:
    oldest = today - timedelta(days=_RETENTION - 1)
    con.execute(
        "DELETE FROM activity_totals WHERE day < ? OR day > ?",
        (oldest.isoformat(), today.isoformat()),
    )


def _observe(app: str, tick: float) -> None:
    global _last_sample, _focus_seconds
    if not _breaks or app not in _FOCUS_APPS:
        _focus_seconds = 0
    elif app != _current or tick - _last_sample > 2 * INTERVAL_S:
        _focus_seconds = INTERVAL_S
    else:
        _focus_seconds += INTERVAL_S
    _last_sample = tick


def break_suggestion() -> str | None:
    """Return a generic visual tip only to an active HUD. Never queue speech."""
    global _focus_seconds
    with _lock:
        if not (_enabled and _breaks and _focus_seconds >= 3600):
            return None
        now = datetime.now()
        if not 9 <= now.hour < 18 or time.monotonic() - _last_sample > 10:
            _focus_seconds = 0
            return None
        with db() as con:
            today = now.date().isoformat()
            result = con.execute(
                "INSERT INTO break_budget VALUES (1,?,1,?) "
                "ON CONFLICT(id) DO UPDATE SET day=excluded.day, "
                "count=CASE WHEN day=excluded.day THEN count+1 ELSE 1 END, "
                "last=excluded.last WHERE (day<excluded.day OR "
                "(day=excluded.day AND count<2)) AND excluded.last-last>=10800",
                (today, now.timestamp()),
            )
        _focus_seconds = 0
        if result.rowcount:
            return "You’ve been focused for about an hour. Would a short break help?"
        return None


def _sample(today: date) -> None:
    global _current
    with _lock:
        if not _enabled:
            return
        revision = _revision
    try:
        app = _foreground_app()
    except OSError:
        app = None
    with _lock:
        if not _enabled or _revision != revision:
            return
        _observe(app or "", time.monotonic())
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


def search_scope() -> tuple[date, int]:
    """Bind a one-time history request without reading totals or enabling sampling."""
    with _lock:
        return date.today(), _revision


def search_totals(scope: tuple[date, int], terms: list[str]) -> list[str] | None:
    """Search only previously recorded, retained app names, including while paused."""
    today, revision = scope
    days = {(today - timedelta(days=i)).isoformat() for i in range(_RETENTION)}
    allowed = {
        name
        for exe, name in _NAMES.items()
        if exe not in _EXCLUDED and all(term in name.casefold() for term in terms)
    }
    with _lock:
        if today != date.today() or revision != _revision:
            return None
        if not allowed:
            return []
        totals: dict[str, int] = {}
        with db() as con:
            rows = con.execute(
                "SELECT day,app,seconds FROM activity_totals WHERE day BETWEEN ? AND ?",
                (min(days), max(days)),
            )
            for day, app, seconds in rows:
                if (
                    day in days
                    and app in allowed
                    and type(seconds) is int
                    and 0 < seconds <= 86400
                ):
                    totals[app] = totals.get(app, 0) + seconds
    ranked = sorted(totals, key=lambda name: (-totals[name], name))
    return [f"{name}, {totals[name] / 60:.1f} minutes" for name in ranked]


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
            "current_app": (_current or None)
            if _enabled and requested_day == today
            else None,
            "enabled": _enabled,
        }


def _history_snapshot(con: Any) -> tuple[int, str]:
    """Keep only the row count and a change detector in the pending approval."""
    digest = hashlib.sha256()
    count = 0
    for row in con.execute(
        "SELECT day,app,seconds FROM activity_totals ORDER BY day,app"
    ):
        digest.update(repr(row).encode("utf-8"))
        count += 1
    return count, digest.hexdigest()


def prepare(text: str) -> str | dict[str, Any]:
    if _CLEAR.match(text):
        if not _CLEAR.fullmatch(text):
            return "To remove all saved app totals, say clear my activity history."
        with _lock:
            if _enabled:
                return "Pause activity tracking first, then ask again."
            with db() as con:
                snapshot = _history_snapshot(con)
            if not snapshot[0]:
                return "No saved app totals to clear."
            return {
                "confirm": (
                    f"Delete all saved daily app totals on this PC "
                    f"({snapshot[0]} records)? This cannot be undone. "
                    "Say confirm to delete or cancel to keep them."
                ),
                "action": "local_activity",
                "args": {"clear_history": snapshot, "revision": _revision},
            }
    if suggestion := _BREAK_CONTROL.fullmatch(text):
        enable = suggestion[1].lower() in {"enable", "start"}
        with _lock:
            if not _enabled:
                return "Break suggestions are off. Enable activity tracking first."
            if enable == _breaks:
                return (
                    "Break suggestions already on."
                    if enable
                    else "Break suggestions already off."
                )
            prompt = (
                "Show a visual break suggestion after an hour in a supported work app? "
                "At most twice daily between 9 am and 6 pm. Save the latest time "
                "and daily count locally. Pause tracking or restart to stop."
                if enable
                else "Turn off break suggestions?"
            )
            return {
                "confirm": prompt + " Say yes or cancel.",
                "action": "local_activity",
                "args": {"breaks": enable, "revision": _revision},
            }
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
    global _enabled, _revision, _current, _breaks, _focus_seconds
    if "clear_history" in args:
        with _lock:
            if _enabled or _revision != args["revision"]:
                return "Tracking settings changed. Ask again."
            with db() as con:
                con.execute("BEGIN IMMEDIATE")
                if _history_snapshot(con) != args["clear_history"]:
                    return "App totals changed. Review them again."
                con.execute("DELETE FROM activity_totals")
            _revision += 1
        return "Cleared saved app totals. Tracking remains off."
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
        _revision += 1
        _focus_seconds = 0
        if "breaks" in args:
            _breaks = _enabled and args["breaks"]
            return "Break suggestions on." if _breaks else "Break suggestions off."
        _breaks = False
        _enabled = args["enabled"]
        _current = ""
        return (
            "Tracking enabled until pause or restart."
            if _enabled
            else "Tracking paused."
        )
