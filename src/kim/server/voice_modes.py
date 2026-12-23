"""Session-only speech styles. A style may remove tools, never grant one."""

from __future__ import annotations

import re
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class Mode:
    tone: str
    suggestion: str
    tools: frozenset[str]


MODES = {
    "secretary": Mode(
        "Use short, organised sentences with dates and next steps first.",
        "Try listing your reminders.",
        frozenset(
            {
                "set_reminder",
                "cancel_reminder",
                "list_reminders",
                "remember",
                "recall",
                "local_goals",
                "local_calendar",
                "local_projects",
            }
        ),
    ),
    "developer": Mode(
        "Use precise technical language. Separate observations from hypotheses.",
        "Try checking your laptop health.",
        frozenset({"system_status", "local_connectivity"}),
    ),
    "researcher": Mode(
        "Explain evidence and uncertainties. Never invent a citation.",
        "Ask me to compare two explanations or recall your saved notes.",
        frozenset({"recall"}),
    ),
    "companion": Mode(
        "Speak warmly and casually. Ask one thoughtful follow-up at a time.",
        "Try asking for a story.",
        frozenset(),
    ),
}
_sessions: dict[str, str] = {}
_lock = Lock()
_SWITCH = re.compile(
    r"(?:(?:switch|change) to |use |enter )?"
    r"(secretary|developer|researcher|(?:casual )?companion|standard|default) mode",
    re.I,
)
DENIED = "That tool is unavailable in this mode."


def command(session: str, text: str) -> str | None:
    match = _SWITCH.fullmatch(text)
    with _lock:
        if match:
            name = match[1].lower().removeprefix("casual ")
            if name in {"standard", "default"}:
                _sessions.pop(session, None)
            elif session in _sessions or len(_sessions) < 1024:
                _sessions[session] = name
            else:
                return "No space for another mode. Your current settings are unchanged."
        elif text.lower() not in {
            "what mode am i in",
            "what mode are you in",
            "which mode is active",
        }:
            return None
        name = _sessions.get(session)
    if not name:
        return "Standard mode. Try secretary, developer, researcher or companion mode."
    return f"{name.title()} mode. {MODES[name].suggestion}"


def current(session: str) -> Mode | None:
    with _lock:
        return MODES.get(_sessions.get(session, ""))


def allows(session: str, name: str) -> bool:
    mode = current(session)
    return mode is None or name in mode.tools


def clear(session: str) -> None:
    with _lock:
        _sessions.pop(session, None)
