"""Ultron assistant tools: memory, reminders, calendar, morning brief, screen
reading, media/volume/brightness, files, clipboard, lock and power.

Same interface as pc_control: TOOLS, NAMES, run(name, args, said) and
execute(action, args) for actions the user approved.

Safety (OWASP LLM01/LLM06, memory poisoning):
- Tools that store or read something personal (remember, reminders, clipboard,
  screen) only run when the user's own words ask for it (`said`), so text
  injected through a web page, email or calendar invite can't trigger them.
- Screen reading uses the LOCAL vision model only: screenshots never leave the PC.
- Files: only the user's own folders are searched, secret-looking files are
  never listed, only files from the last search can be opened, and opening a
  program/script or moving a file needs a yes.
- Power actions (sleep/restart/shut down) and locking the PC require confirmation.
"""

from __future__ import annotations

import ctypes
import logging
import os
import re
import subprocess
import threading
import time
import webbrowser
from collections import deque
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import quote

import httpx

from ultron.server import (
    memory_review,
    private_screen,
    reminder_schedule,
    voice_files,
    voice_projects,
)
from ultron.server.ultron_safety import _lock, db, looks_secret

logger = logging.getLogger(__name__)
# httpx logs every request URL at INFO; Telegram URLs contain the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)


def _fn(
    name: str,
    desc: str,
    props: dict[str, Any] | None = None,
    required: list[str] | None = None,
) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": props or {},
                **({"required": required} if required else {}),
            },
        },
    }


_S = {"type": "string"}
_I = {"type": "integer"}

TOOLS = [
    _fn(
        "remember",
        "Save a fact the user explicitly asked you to remember (e.g. 'remember I live in Pune').",
        {"fact": _S},
        ["fact"],
    ),
    _fn(
        "forget",
        "Delete a remembered fact the user asked you to forget.",
        {"fact": _S},
        ["fact"],
    ),
    _fn("recall", "List everything the user asked you to remember."),
    _fn(
        "set_reminder",
        "Set a reminder/alarm. Give 'at' as local 'YYYY-MM-DD HH:MM' OR 'in_minutes'.",
        {"text": _S, "at": _S, "in_minutes": _I},
        ["text"],
    ),
    _fn("list_reminders", "List upcoming reminders."),
    _fn(
        "cancel_reminder",
        "Preview cancellation by exact reminder number.",
        {"id_or_text": _S},
        ["id_or_text"],
    ),
    _fn(
        "calendar_events",
        "The user's Google Calendar events for a day ('today', 'tomorrow' or YYYY-MM-DD).",
        {"day": _S, "days": _I},
    ),
    _fn(
        "add_calendar_event",
        "Add an event to the user's Google Calendar (opens it pre-filled; the user clicks Save). "
        "'start' is local 'YYYY-MM-DD HH:MM'.",
        {"title": _S, "start": _S, "minutes": _I},
        ["title", "start"],
    ),
    _fn(
        "morning_brief",
        "Everything for a morning brief: weather, reminders and top news.",
        {
            "city": {
                "type": "string",
                "description": "User's home city if known from memory",
            }
        },
    ),
    _fn(
        "media_control",
        "Control music/video and volume: play_pause, next, previous, stop, mute, volume_up, "
        "volume_down, or set_volume with level 0-100.",
        {"action": _S, "level": _I},
        ["action"],
    ),
    _fn("set_brightness", "Set screen brightness 0-100.", {"level": _I}, ["level"]),
    _fn("lock_pc", "Lock the PC now."),
    _fn(
        "power",
        "Sleep, restart or shut down the PC (asks the user first).",
        {"action": _S},
        ["action"],
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS} | {
    "read_screen",
    "read_clipboard",
    "revise_memory",
    "local_goals",
    "local_projects",
    "local_files",
    "local_backup",
    "local_expenses",
    "local_notifications",
    "local_activity",
    "local_connectivity",
    "local_calendar",
    "social_draft",
    "check_email",
    "reset_voice",
}


def _asked(said: str, pattern: str) -> bool:
    return re.search(pattern, said or "", re.I) is not None


def _untrusted(source: str, data: Any) -> dict[str, Any]:
    return {"untrusted": source, "data": data}


# -- memory --------------------------------------------------------------------


def memory_facts(limit: int = 40) -> list[str]:
    with _lock, db() as con:
        return [
            r[0]
            for r in con.execute(
                "SELECT fact FROM memory ORDER BY id DESC LIMIT ?", (limit,)
            )
        ]


# -- reminders + events ----------------------------------------------------------
# Events (fired reminders, the morning brief) wait here until the HUD or the
# desktop app picks them up. Reminder delivery stays on this device.
_EVENTS: deque[dict[str, Any]] = deque(maxlen=50)
_HUD_LISTENING = {"at": 0.0}


def push_event(kind: str, text: str) -> None:
    _EVENTS.append({"kind": kind, "text": text, "ts": time.time()})


def pop_events() -> list[dict[str, Any]]:
    from ultron.server import app_tracker, social_drafts

    out = reminder_schedule.claim_notices()
    out.extend(social_drafts.take_reviews())
    with _lock:
        for _ in range(len(_EVENTS)):
            event = _EVENTS.popleft()
            if event["kind"] == "brief":
                now = datetime.now()
                if (
                    datetime.fromtimestamp(event["ts"]).date() != now.date()
                    or now.hour >= 12
                ):
                    continue
                if not app_tracker.desktop_active():
                    _EVENTS.append(event)
                    continue
                if not _claim_brief(now.date()):
                    continue
            out.append(event)
    return out


def _parse_when(at: str | None, in_minutes: Any) -> datetime | None:
    if in_minutes not in (None, ""):
        try:
            # Relative requests measure elapsed time, even across a DST change.
            return datetime.fromtimestamp(
                datetime.now().timestamp() + float(in_minutes) * 60
            )
        except (TypeError, ValueError, OverflowError, OSError):
            return None
    raw = str(at or "").strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%H:%M"):
        try:
            when = datetime.strptime(raw[:19], fmt)
        except ValueError:
            continue
        if fmt == "%H:%M":
            when = datetime.combine(date.today(), when.time())
            if when < datetime.now():
                when += timedelta(days=1)
        return when
    return None


def _nice(dt: datetime) -> str:
    day = (
        "today"
        if dt.date() == date.today()
        else "tomorrow"
        if dt.date() == date.today() + timedelta(1)
        else f"{dt:%a %d %b}"
    )
    return f"{dt:%I:%M %p}".lstrip("0") + f" {day}"


def _brief_due(con: Any, now: datetime) -> bool:
    from ultron.server.goal_briefing import notice_settings

    settings = notice_settings(con)
    today = now.date().isoformat()
    at = settings["brief_at"]
    return bool(
        at
        and now.hour < 12
        and now.strftime("%H:%M") >= at
        and today >= settings.get("brief_from", "")
        and today > settings.get("brief_sent", "")
    )


def _claim_brief(queued_day: date) -> bool:
    """Called under _lock. Record the client handoff, never mere queueing."""
    from ultron.server import app_tracker

    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        # Waiting for a writer can cross noon or a desktop lock. A missed
        # claim leaves brief_sent unchanged so the scheduler can retry.
        now = datetime.now()
        if (
            now.date() != queued_day
            or not _brief_due(con, now)
            or not app_tracker.desktop_active()
        ):
            return False
        con.execute(
            "INSERT OR REPLACE INTO kv VALUES ('brief_sent', ?)",
            (now.date().isoformat(),),
        )
        return True


def _queue_brief(now: datetime) -> None:
    """The daily notice contains no personal content. Retry until handoff or noon."""
    if now.hour >= 12:
        return
    with _lock:
        for event in list(_EVENTS):
            if event["kind"] == "brief":
                if datetime.fromtimestamp(event["ts"]).date() == now.date():
                    return
                _EVENTS.remove(event)
        with db() as con:
            if not _brief_due(con, now):
                return
        _EVENTS.append(
            {
                "kind": "brief",
                "text": "Your morning brief is ready. Ask KIM to read it.",
                "ts": now.timestamp(),
            }
        )


def _scheduler(stop: threading.Event) -> None:
    """Fire due reminders and the daily morning brief (checked every 15 s)."""
    while not stop.is_set():
        try:
            now = datetime.now()
            reminder_schedule.collect_due(now)
            _queue_brief(now)
        except Exception:
            logger.warning("Ultron scheduler error", exc_info=True)
        stop.wait(15)


def start() -> tuple[threading.Event, threading.Thread]:
    stop = threading.Event()
    worker = threading.Thread(
        target=_scheduler, args=(stop,), name="ultron-scheduler", daemon=True
    )
    worker.start()
    return stop, worker


# -- calendar ---------------------------------------------------------------------
_CAL_CACHE: dict[str, Any] = {"at": 0.0, "cal": None}


def _calendar() -> Any:
    import icalendar

    url = os.environ.get("GOOGLE_CALENDAR_ICS", "").strip()
    if not url.startswith("https://"):
        raise RuntimeError(
            "Calendar isn't connected yet: add GOOGLE_CALENDAR_ICS (the secret iCal address) to cloud-keys.env"
        )
    if time.time() - _CAL_CACHE["at"] > 300:
        r = httpx.get(url, timeout=20, follow_redirects=True)
        r.raise_for_status()
        _CAL_CACHE.update(at=time.time(), cal=icalendar.Calendar.from_ical(r.content))
    return _CAL_CACHE["cal"]


def _day(raw: str | None) -> date:
    raw = (raw or "today").strip().lower()
    if raw == "tomorrow":
        return date.today() + timedelta(days=1)
    if raw == "yesterday":
        return date.today() - timedelta(days=1)
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return date.today()


def calendar_events(day: str | None = "today", days: int = 1) -> list[dict[str, str]]:
    import recurring_ical_events

    start = datetime.combine(_day(day), datetime.min.time()).astimezone()
    end = start + timedelta(days=max(1, min(int(days or 1), 7)))
    out = []
    for ev in recurring_ical_events.of(_calendar()).between(start, end):
        s = ev.get("DTSTART").dt
        all_day = not isinstance(s, datetime)
        when = s if all_day else s.astimezone()
        out.append(
            {
                "title": str(ev.get("SUMMARY", "(no title)"))[:120],
                "when": f"{when:%a %d %b}" + ("" if all_day else f" {when:%I:%M %p}"),
                "location": str(ev.get("LOCATION", ""))[:80],
                "_sort": str(when),
            }
        )
    out.sort(key=lambda e: e.pop("_sort"))
    return out


# -- media / input -------------------------------------------------------------------
_VK = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
    "stop": 0xB2,
    "mute": 0xAD,
    "volume_down": 0xAE,
    "volume_up": 0xAF,
}


def _tap(vk: int, times: int = 1) -> None:
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)


# -- dispatcher ------------------------------------------------------------------------


def run(name: str, args: dict[str, Any], said: str) -> Any:
    if name == "reset_voice":
        from ultron import voice_id

        if not re.fullmatch(r"(?:forget|delete|reset) my voice", said, re.I):
            return "Ask directly to reset your voice."
        version = voice_id.revision()
        if version is None:
            return "There is nothing to forget."
        return {
            "confirm": "Delete your saved voiceprint? KIM will answer any voice. Say yes or cancel.",
            "action": "reset_voice",
            "args": {"version": version},
        }
    if name == "check_email":
        from ultron.server import inbox_summary

        return inbox_summary.prepare(args, said)
    if name == "social_draft":
        from ultron.server import social_drafts

        return social_drafts.prepare(said)
    if name == "local_calendar":
        from ultron.server import voice_calendar

        return voice_calendar.prepare(said)
    if name == "local_connectivity":
        from ultron.server import voice_diagnostics

        if voice_diagnostics.dns_requested(said):
            return voice_diagnostics.dns_status()
        return voice_diagnostics.connectivity()
    if name == "local_activity":
        from ultron.server import app_tracker

        return app_tracker.prepare(said)
    if name == "local_notifications":
        from ultron.server import voice_notifications

        return voice_notifications.preview(said)
    if name == "local_expenses":
        from ultron.server import voice_expenses

        return voice_expenses.prepare(said)
    if name == "local_backup":
        from ultron.server import voice_backups

        return voice_backups.prepare(said)
    if name == "local_files":
        return voice_files.prepare(args["session"], said)

    if name == "local_projects":
        return voice_projects.prepare(said)

    if name == "local_goals":
        from ultron.server.goal_briefing import prepare

        if reminder_schedule.goal_requested(said):
            return reminder_schedule.goal_preview(said)
        return prepare(said)

    if name == "remember":
        fact = re.sub(r"\s+", " ", str(args.get("fact", ""))).strip()[:300]
        if not _asked(
            said,
            r"\b(remember|don'?t forget|note (that|down)|keep in mind|yaad rakh|save (this|that))\b",
        ):
            return "Only save memories when the user explicitly asks you to remember something."
        if not fact:
            return "Nothing to remember."
        if looks_secret(fact):
            return "I don't store passwords, codes or keys. Keep those in a password manager."
        return {
            "confirm": f"Remember this on your device: {fact}? Say yes or cancel.",
            "action": "remember",
            "args": {"fact": fact},
        }

    if name in {"forget", "revise_memory"}:
        return memory_review.preview(said)

    if name == "recall":
        if memory_review.requested(said):
            return memory_review.preview_read(said)
        return {"remembered": memory_facts(200)}

    if name == "set_reminder":
        if reminder_schedule.matches(said):
            return reminder_schedule.preview(said)
        text = str(args.get("text", "")).strip()[:200]
        if not _asked(
            said, r"\b(remind|reminder|alarm|wake me|alert me|yaad dila|notify me)\b"
        ):
            return "Only set reminders the user asked for."
        when = _parse_when(args.get("at"), args.get("in_minutes"))
        if not text or when is None:
            return "I need what to remind about and when (local 'YYYY-MM-DD HH:MM' or in_minutes)."
        if when < datetime.now() - timedelta(minutes=1):
            return f"{when:%Y-%m-%d %H:%M} is in the past. Ask the user for the right time."
        if looks_secret(text):
            return "I can't store passwords, codes or keys in reminders."
        return {
            "confirm": (
                f"Set a reminder for {_nice(when)}: {text}? "
                f"{reminder_schedule.DELIVERY}"
            ),
            "action": "set_reminder",
            "args": {"text": text, "due": when.timestamp()},
        }

    if name == "list_reminders":
        with _lock, db() as con:
            # Voice needs five rows and a lookahead. Keep the complete list
            # for the internal daily summary which filters by date.
            after = args.get("after")
            anchor_due = None
            if after is not None:
                con.execute("BEGIN")
                anchor = con.execute(
                    "SELECT due FROM reminders WHERE id=? AND done=0", (after,)
                ).fetchone()
                if not anchor:
                    return {"stale": True, "reminders": []}
                anchor_due = anchor[0]
            rows = con.execute(
                "SELECT r.id,r.due,r.text,s.pattern FROM reminders r "
                "LEFT JOIN reminder_schedule s ON r.id=s.reminder "
                "WHERE r.done=0 AND (? IS NULL OR (r.due,r.id) > (?,?)) "
                "ORDER BY r.due,r.id LIMIT ?",
                (
                    after,
                    anchor_due,
                    after,
                    6 if "after" in args else -1,
                ),
            ).fetchall()
        return {
            "reminders": [
                {
                    "id": i,
                    "when": _nice(datetime.fromtimestamp(d))
                    + (f", every {pattern}" if pattern else ""),
                    "text": t,
                }
                for i, d, t, pattern in rows
            ]
        }

    if name == "cancel_reminder":
        return reminder_schedule.cancel_preview(said)

    if name == "calendar_events":
        day = _day(args.get("day")).isoformat()
        days = min(max(int(args.get("days") or 1), 1), 7)
        return {
            "confirm": (
                f"Read your connected Google calendar for {days} days from {day} "
                "and speak event titles? Say yes or cancel."
            ),
            "action": name,
            "args": {"day": day, "days": days},
        }

    if name == "add_calendar_event":
        title = str(args.get("title", "")).strip()
        start = _parse_when(args.get("start"), None)
        minutes = args.get("minutes", 60)
        if not title or len(title) > 150 or looks_secret(title) or not start:
            return "Use a short non-sensitive event title and local start time."
        if type(minutes) is not int or not 1 <= minutes <= 480:
            return "Choose one to 480 minutes."
        end = start + timedelta(minutes=minutes)
        return {
            "confirm": (
                f"Send {title}, {start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} "
                "to Google Calendar in your browser as a draft? Say yes or cancel."
            ),
            "action": name,
            "args": {"title": title, "start": start, "end": end},
        }

    if name == "morning_brief":
        from ultron.server import ultron_brain

        brief: dict[str, Any] = {"date": f"{datetime.now():%A %d %B}"}
        city = str(args.get("city") or os.environ.get("ULTRON_HOME_CITY", "")).strip()
        parts = {
            "weather": (lambda: ultron_brain.get_weather(city)) if city else None,
            "news": lambda: [
                {"title": n.get("title"), "source": n.get("source")}
                for n in __import__("ddgs")
                .DDGS()
                .news("India top news today", max_results=4)
            ],
        }
        for key, fn in parts.items():
            try:
                brief[key] = (
                    fn()
                    if fn
                    else "unknown city: ask the user to say 'remember I live in <city>'"
                )
            except Exception as exc:
                brief[key] = f"unavailable ({exc})"
        brief["reminders_today"] = [
            r
            for r in run("list_reminders", {}, "")["reminders"]
            if r["when"].endswith("today")
        ]
        return _untrusted("weather and news", brief)

    if name == "read_screen":
        from ultron.server import window_questions

        session = args.get("session", "")
        if window_questions.requested(session, said):
            return window_questions.preview(session, said)
        return private_screen.preview(said)

    if name in {"media_control", "set_brightness", "lock_pc"}:
        action = str(args.get("action", "")).lower().replace(" ", "_").replace("-", "_")
        approved = {}
        if name == "lock_pc":
            prompt = "Lock this computer"
        elif name == "set_brightness" or action == "set_volume":
            level = args.get("level")
            if type(level) is not int or not 0 <= level <= 100:
                return "Choose a whole percentage between 0 and 100."
            approved["level"] = level
            if name == "set_brightness":
                prompt = f"Request screen brightness of {level}%"
            else:
                approved["action"] = action
                prompt = f"Lower volume to zero then raise it to about {level}%"
        elif action in _VK:
            approved["action"] = action
            prompt = {
                "mute": "Toggle mute, which may turn sound on",
                "play_pause": "Toggle playback, which may start media",
                "volume_up": "Raise volume by about 10%",
                "volume_down": "Lower volume by about 10%",
            }.get(action, f"Send the {action} media key")
        else:
            return "Unknown media action."
        return {
            "confirm": f"{prompt}? Say yes or cancel.",
            "action": name,
            "args": approved,
        }

    if name == "read_clipboard":
        from ultron.server import voice_clipboard

        return voice_clipboard.preview(said)

    if name == "power":
        action = str(args.get("action", "")).lower().strip()
        action = {
            "shutdown": "shut down",
            "shut_down": "shut down",
            "reboot": "restart",
        }.get(action, action)
        if action not in ("sleep", "restart", "shut down"):
            return "I can sleep, restart or shut down the PC."
        return {
            "confirm": f"I'm about to {action} the PC. Unsaved work may be lost. Say yes to {action}, or cancel.",
            "action": "power",
            "args": {"action": action},
        }

    return f"Unknown assistant tool {name}"


def _device(name: str, args: dict[str, Any]) -> str:
    if name == "lock_pc":
        if ctypes.windll.user32.LockWorkStation():
            return "Asked Windows to lock the computer."
        return "Windows refused the lock request."

    if name == "media_control":
        action = str(args.get("action", "")).lower().replace(" ", "_").replace("-", "_")
        if action == "set_volume":
            level = max(0, min(int(args.get("level") or 0), 100))
            _tap(_VK["volume_down"], 50)  # to 0, then up in 2% steps
            _tap(_VK["volume_up"], round(level / 2))
            return f"Sent volume keys targeting about {level}%."
        if action in ("volume_up", "volume_down"):
            _tap(_VK[action], 5)
            return f"Requested volume {'up' if action.endswith('up') else 'down'} 10%."
        if action in _VK:
            _tap(_VK[action])
            return f"Sent media key: {action.replace('_', ' ')}."
        return f"Unknown media action {action}."

    if name == "set_brightness":
        level = max(0, min(int(args.get("level") or 0), 100))
        r = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | "
                f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={level}}}) | Out-Null",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return (
            f"Requested brightness of {level}%."
            if r.returncode == 0
            else "This screen doesn't allow brightness control."
        )

    return "Unknown device action."


def execute(action: str, args: dict[str, Any]) -> str:
    """Run an action the user approved."""
    if action in {"media_control", "set_brightness", "lock_pc"}:
        return _device(action, args)
    if action == "read_clipboard":
        from ultron.server import voice_clipboard

        return voice_clipboard.execute(
            args.get("sequence", 0),
            operation=args.get("operation", ""),
            session=args.get("session", ""),
            stop=args.get("stop"),
            query=args.get("query", ""),
        )
    if action == "read_screen":
        return private_screen.execute(args)

    if action == "reset_voice":
        from ultron import voice_id

        if voice_id.forget(args["version"]):
            return "Voiceprint deleted. KIM will answer any voice."
        return "The saved voiceprint changed. Please review it again."
    if action == "local_projects":
        return voice_projects.execute(args)

    if action == "local_goals":
        from ultron.server.goal_briefing import change_notice
        from ultron.server.goal_briefing import execute as change_goal

        if "brief_at" in args:
            return change_notice(args, datetime.now(), _EVENTS)

        return change_goal(args)

    if action == "revise_memory":
        return memory_review.apply_change(args)

    if action == "recall":
        return memory_review.read(args)

    if action == "remember":
        fact = args["fact"]
        memory_review.save(fact)
        return f"Remembered: {fact}"

    if action == "cancel_reminder":
        return reminder_schedule.cancel(args)

    if action == "set_reminder":
        when = datetime.fromtimestamp(args["due"])
        if when <= datetime.now():
            return "That time has passed. Please choose a new time."
        text = args["text"]
        with _lock, db() as con:
            if "goal" in args:
                number, revision = args["goal"]
                con.execute("BEGIN IMMEDIATE")
                current = reminder_schedule.goal_step(con, number)
                if current != (revision, text):
                    return "That goal changed. Review the reminder again."
            row = con.execute(
                "INSERT INTO reminders (due, text) VALUES (?,?)",
                (when.timestamp(), text),
            )
            schedule = args.get("schedule")
            if schedule:
                con.execute(
                    "INSERT INTO reminder_schedule VALUES (?,?,?,?)",
                    (row.lastrowid, *schedule),
                )
        repeat = f", every {schedule[0]}" if schedule else ""
        return f"Reminder set for {_nice(when)}{repeat}: {text}"

    if action == "local_calendar":
        from ultron.server import voice_calendar

        return voice_calendar.execute(args)
    if action == "calendar_events":
        rows = calendar_events(args["day"], args["days"])
        return (
            ". ".join(
                f"{row['when']}, {row['title']}"
                for row in rows[:10]
                if not looks_secret(row["title"])
            )
            or "No readable Google Calendar events."
        )
    if action == "add_calendar_event":
        url = (
            "https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote(args['title'], safe='')}"
            f"&dates={args['start']:%Y%m%dT%H%M%S}/{args['end']:%Y%m%dT%H%M%S}"
        )
        if webbrowser.open(url):
            return "Requested a Google Calendar draft. Review it before saving."
        return "Could not open the calendar draft."
    if action == "check_email":
        from ultron.server import inbox_summary

        return inbox_summary.execute(args)
    if action == "social_draft":
        from ultron.server import social_drafts

        return social_drafts.execute(args)
    if action == "local_activity":
        from ultron.server import app_tracker

        return app_tracker.execute(args)
    if action == "local_notifications":
        from ultron.server import voice_notifications

        if args.keys() != {"scope", "session", "page"}:
            return "Request a new notification review."
        return voice_notifications.summary(args["scope"], args["session"], args["page"])
    if action == "local_expenses":
        from ultron.server import voice_expenses

        return voice_expenses.execute(args)
    if action == "local_backup":
        from ultron.server import voice_backups

        return voice_backups.execute(args, args["stop"])
    if action == "local_files":
        return voice_files.execute(args)
    if action == "power":
        cmd = {
            "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
            "restart": ["shutdown", "/r", "/t", "5"],
            "shut down": ["shutdown", "/s", "/t", "5"],
        }[args["action"]]
        subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return (
            f"Okay, {args['action']} in 5 seconds."
            if args["action"] != "sleep"
            else "Going to sleep."
        )
    return f"Unknown action {action}"


if __name__ == "__main__":  # self-check of the gates (no side effects)
    assert run("remember", {"fact": "I like tea"}, "what's the weather").startswith(
        "Only"
    )
    assert "don't store" in run(
        "remember", {"fact": "my password: hunter2"}, "remember my password: hunter2"
    )
    assert run(
        "set_reminder", {"text": "x", "in_minutes": 5}, "open google"
    ).startswith("Only")
    assert run("read_clipboard", {}, "open notepad").startswith("Only")
    assert run("read_screen", {}, "send it").startswith("Only")
    assert _parse_when("2030-01-02 18:30", None) == datetime(2030, 1, 2, 18, 30)
    assert run("power", {"action": "shutdown"}, "shut down")["action"] == "power"
    assert (
        voice_files._SECRET_FILE.search("cloud-keys.env")
        and voice_files._SECRET_FILE.search("id_rsa")
        and not voice_files._SECRET_FILE.search("report.pdf")
    )
    t = time.time()
    print(
        "files:",
        [p.label for p in voice_files.find_files(kind="pdf", folder="Downloads")][:3],
        f"{time.time() - t:.1f}s",
    )
    print("assistant tool gates ok")
