"""Everyday commands that must act at once: timers, alarms and websites."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Callable
from urllib.parse import quote_plus

from kim.server import voice_modes, voice_numbers
from kim.server.kim_safety import _lock, db, log_action

_AMOUNT = r"(\d{1,4}|an?|[a-z]+(?:[ -][a-z]+)?)"
_UNIT = r"[ -]?(second|sec|minute|min|hour|hr)s?"
_SET = r"(?:set|start|create|put|i need|i want|give)(?: me)?(?: up)? (?:a |an |the )?"
_TIMERS = (
    re.compile(rf"(?:{_SET})?timer (?:on )?(?:for |of )?{_AMOUNT}{_UNIT}", re.I),
    re.compile(rf"(?:{_SET})?countdown (?:for |of )?{_AMOUNT}{_UNIT}", re.I),
    re.compile(rf"(?:{_SET})?{_AMOUNT}{_UNIT} countdown", re.I),
    re.compile(rf"wake me(?: up)? (?:in|after) {_AMOUNT}{_UNIT}", re.I),
    re.compile(rf"{_AMOUNT}{_UNIT} ka timer(?: lagao| laga do| set karo)?", re.I),
    re.compile(rf"(?:{_SET})?{_AMOUNT}{_UNIT} timer", re.I),
    re.compile(rf"remind me (?:in|after) {_AMOUNT}{_UNIT}", re.I),
)
_AFTER = re.compile(rf"remind me (?:in|after) {_AMOUNT}{_UNIT} to (.{{1,200}})", re.I)
_TASK_FIRST = re.compile(
    rf"remind me to (.{{1,200}}) (?:in|after) {_AMOUNT}{_UNIT}", re.I
)
_ALARM = re.compile(rf"(?:{_SET}alarm (?:for|at)|wake me(?: up)? at) (.{{1,30}})", re.I)
_CANCEL = re.compile(
    r"(?:cancel|stop|delete|remove) (?:the |my |all )?(timer|alarm)s?", re.I
)
_SITES = {
    "youtube": "youtube.com",
    "google": "google.com",
    "gmail": "mail.google.com",
    "whatsapp web": "web.whatsapp.com",
    "facebook": "facebook.com",
    "instagram": "instagram.com",
    "github": "github.com",
}
_OPEN = re.compile(rf"open ({'|'.join(_SITES)})", re.I)
_SEARCH = re.compile(
    r"(?:open (google|chrome|edge|youtube) and )?search (?:(google|youtube) )?"
    r"for (.{1,120}?)(?: on (google|youtube))?",
    re.I,
)
_PLAY = re.compile(r"play (.{1,120}?) on youtube", re.I)
_BARE = re.compile(rf"(?:{_SET})?timer (?:for )?(\d{{1,4}})", re.I)  # minutes
_SECONDS = {"second": 1, "minute": 60, "hour": 3600}
_SHORT = {"sec": "second", "min": "minute", "hr": "hour"}
_POLITE = re.compile(
    r"^(?:(?:can|could|would|will) you )?(?:please )?|,? please$", re.I
)
# What KIM says after setting one. Heard back, it must not reach the chat model,
# which then claims things that never happened.
_OWN_CONFIRMATION = re.compile(r"(?:timer|alarm) set for .{1,40}", re.I)
_WANTS_TIMER = re.compile(r"(?:set|start|create|put)\b.*\b(?:timer|alarm)\b.*", re.I)

Tool = Callable[[str, dict[str, Any], str], str]


def _unit(spoken: str) -> str:
    unit = spoken.lower()
    return _SHORT.get(unit, unit)


def _seconds(amount: str, unit: str) -> int | None:
    one = amount.lower() in {"a", "an", "ek"}
    count = 1 if one else voice_numbers.number(amount)
    total = (count or 0) * _SECONDS[_unit(unit)]
    return total if 1 <= total <= 7 * 86400 else None


def _save(kind: str, label: str, due: float) -> None:
    from kim.server import assistant_tools

    args = {"text": f"{kind}: {label}", "due": due}
    assistant_tools.execute("set_reminder", args)
    log_action("assistant", "set_reminder", args, f"{kind} set")


def _timer(amount: str, unit: str) -> str | None:
    if not (seconds := _seconds(amount, unit)):
        return None
    unit = _unit(unit)
    count = seconds // _SECONDS[unit]
    label = f"{count} {unit}{'' if count == 1 else 's'}"
    _save("Timer", label, datetime.now().timestamp() + seconds)
    return f"Timer set for {label}."


def _alarm(spoken: str) -> str:
    parsed = voice_numbers.clock(spoken)
    bare_hour = re.fullmatch(r"(?:[1-9]|1[0-2])(?::\d\d)?", spoken.strip())
    if not parsed or bare_hour:
        return "Say the time with AM or PM, such as 7 AM."
    now = datetime.now()
    due = now.replace(hour=parsed[0], minute=parsed[1], second=0, microsecond=0)
    if due <= now:
        due += timedelta(days=1)
    day = "today" if due.date() == now.date() else "tomorrow"
    label = f"{due:%I:%M %p}".lstrip("0")
    _save("Alarm", label, due.timestamp())
    return f"Alarm set for {label} {day}."


def _cancel(kind: str) -> str:
    with _lock, db() as con:
        count = con.execute(
            "UPDATE reminders SET done=1 WHERE done=0 AND text LIKE ?",
            (f"{kind.title()}: %",),
        ).rowcount
    if not count:
        return f"No {kind} is running."
    return f"Cancelled {count} {kind}{'' if count == 1 else 's'}."


def with_task(text: str) -> tuple[str, int] | None:
    """A reminder phrased another way: (task, minutes) for the usual approval."""
    text = text.rstrip(".?! ")
    if match := _AFTER.fullmatch(text):
        amount, unit, task = match.groups()
    elif match := _TASK_FIRST.fullmatch(text):
        task, amount, unit = match.groups()
    else:
        return None
    seconds = _seconds(amount, unit)
    return (task, seconds // 60) if seconds and seconds >= 60 else None


def _search(text: str) -> tuple[str, str] | None:
    """(site, words) when the sentence names where to search on the web."""
    if match := _PLAY.fullmatch(text):
        return "youtube", match[1]
    match = _SEARCH.fullmatch(text)
    if not match:
        return None
    opened, named, query, after = (part and part.lower() for part in match.groups())
    if not (opened or named or after):
        return None  # "search for ..." alone is answered inside KIM
    site = named or after or ("youtube" if opened == "youtube" else "google")
    return site, match[3]


def run(conv: str, text: str, tool: Tool | None = None) -> str | None:
    """Act on a direct command, or return None so it is handled elsewhere."""
    text = _POLITE.sub("", text.strip().rstrip(".?! "))
    if _OWN_CONFIRMATION.fullmatch(text):
        return (
            "That sounded like my own confirmation, so nothing new was set. "
            "Say list reminders to check."
        )
    if tool and (match := _OPEN.fullmatch(text)):
        url = _SITES[match[1].lower()]
        return tool("open_website", {"url_or_search": url}, text)
    if tool and (found := _search(text)):
        engine, query = found
        path = (
            "google.com/search?q="
            if engine == "google"
            else "youtube.com/results?search_query="
        )
        return tool("open_website", {"url_or_search": path + quote_plus(query)}, text)
    timer = next((m for p in _TIMERS if (m := p.fullmatch(text))), None)
    if not timer and (bare := _BARE.fullmatch(text)):
        timer = re.fullmatch(r"(\d+) (minute)", f"{bare[1]} minute")
    alarm, cancel = _ALARM.fullmatch(text), _CANCEL.fullmatch(text)
    if not (timer or alarm or cancel):
        if _WANTS_TIMER.fullmatch(text):
            return (
                "Say, for example, set a timer for 5 minutes, or set an alarm for 7 AM."
            )
        return None
    if not voice_modes.allows(conv, "set_reminder"):
        return voice_modes.DENIED
    if timer:
        return _timer(*timer.groups())
    return _alarm(alarm[1]) if alarm else _cancel(cancel[1].lower())
