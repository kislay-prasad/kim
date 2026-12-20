"""Short offline examples. Help never passes the topic to an action or model."""

from __future__ import annotations

import re

from ultron.server import voice_modes

_REQUEST = re.compile(
    r"(?:voice commands for|what commands can i use for)(?:\s+(.*))?", re.I | re.S
)
_TOPICS = {
    "goals": (
        ("local_goals",),
        "List my active goals",
        "Read active goals after goal three",
        "Use the last goal number you heard.",
    ),
    "reminders": (
        ("list_reminders", "local_goals", "set_reminder"),
        "List reminders after reminder four",
        "Remind me about the next step for goal one tomorrow at nine AM",
        "Use your own numbers. A confirmed reminder copies the current step once.",
    ),
    "projects": (
        ("local_projects",),
        "List projects",
        "Set project 1 task to finish design",
        "Use your project number. Review the change before confirming.",
    ),
    "calendar": (
        ("local_calendar",),
        "List appointments tomorrow",
        "Add appointment design review tomorrow at 3 pm for 30 minutes",
        "Appointments stay on this PC. To narrow a meeting proposal, add "
        "they are free from ten AM to noon. Use your local time.",
    ),
    "search": (
        ("local_files", "local_activity"),
        "Search local files, mail and messages for Atlas",
        "Search local files and activity for Excel",
        "Use exports under Documents, KIM Search. Review sources before confirming.",
    ),
    "activity": (
        ("local_activity",),
        "Is activity tracking on?",
        "What was I working on yesterday?",
        "Recall uses saved app totals from the past seven days.",
    ),
    "memory": (
        ("recall",),
        "What do you remember about me?",
        "Where did memory one come from?",
        "Use the number of a saved memory.",
    ),
    "files": (
        ("local_files",),
        "Find files named report in Documents",
        "Compare file one with file two",
        "Use the numbers from your latest file search.",
    ),
}
INTRO = "For examples, say voice commands for goals."


def respond(session: str, text: str) -> str | None:
    match = _REQUEST.fullmatch(text)
    if not match:
        return None
    topic = (match[1] or "").strip().lower()
    if topic not in _TOPICS:
        return f"{INTRO} Topics include {', '.join(_TOPICS)}."
    tools, first, second, tip = _TOPICS[topic]
    if not all(voice_modes.allows(session, tool) for tool in tools):
        return voice_modes.DENIED
    return f"Try “{first}” or “{second}”. {tip}"
