"""Short-lived context for explicitly approved questions about a foreground window."""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from ultron.server.ultron_safety import desktop_control_disabled, looks_secret

_WINDOW = r"(?:this|(?:the |my )?(?:active|current)) window"
_QUESTION = r"(?:what|where|why|how|which|can|could|is|does|should)\b.+"
_DIRECT = re.compile(
    rf"(?:in|about) {_WINDOW}[, :]+({_QUESTION})"
    rf"|({_QUESTION}) (?:in|on) {_WINDOW}",
    re.I,
)
_FOLLOW = re.compile(
    rf"(?:(?:and |so )?(?:what should i do next|how (?:can|do) i fix (?:it|that)"
    rf"|what does that mean|where do i click next)|about that window[, :]+{_QUESTION})",
    re.I,
)


@dataclass(frozen=True)
class Context:
    window: tuple[int, int]
    question: str = field(repr=False)
    expires: float
    timer: threading.Timer = field(repr=False)


_sessions: dict[str, Context] = {}
_lock = threading.Lock()


def clear(session: str) -> None:
    with _lock:
        if old := _sessions.pop(session, None):
            old.timer.cancel()


def _current(session: str) -> Context | None:
    with _lock:
        old = _sessions.get(session)
        if old and (time.monotonic() >= old.expires or desktop_control_disabled()):
            _sessions.pop(session).timer.cancel()
            return None
        return old


def requested(session: str, text: str) -> bool:
    from ultron.server import private_screen

    if private_screen.mode(text):
        return False
    return bool(
        _DIRECT.fullmatch(text)
        or (_FOLLOW.fullmatch(text) and _current(session))
        or re.match(rf"^(?:in|about) (?:{_WINDOW}|that window)\b", text, re.I)
    )


def preview(session: str, text: str) -> dict[str, Any] | str:
    from ultron.server import private_screen

    follow = bool(_FOLLOW.fullmatch(text))
    if not session or not (follow or _DIRECT.fullmatch(text)):
        return "Ask a question such as 'In this window, why is Save disabled?'"
    if len(text) > 300 or not text.isprintable() or looks_secret(text):
        return "Use a shorter question without private details."
    if not follow:
        clear(session)
    previous = _current(session) if follow else None
    if follow and not previous:
        return "No recent window question here. Ask about the active window first."
    result = private_screen.preview("describe this window")
    if isinstance(result, str):
        return result
    args = result["args"]
    if previous and previous.window != args["window"]:
        clear(session)
        return "The window changed. Ask a new question."
    args.update(task="question", question=text, follow=follow, session=session)
    usage = (
        "Use your last question with a fresh image?"
        if follow
        else "Keep your question and window identity here for one minute?"
    )
    result["confirm"] = (
        "Capture the entire active window once to answer with local Ollama? "
        f"{usage} Keep that window active and hide private details. Say yes or cancel."
    )
    return result


def prompt(args: dict[str, Any]) -> str | None:
    if args["scope"] != "window" or not args.get("session"):
        return None
    context = ""
    if args["follow"]:
        previous = _current(args["session"])
        if not previous or previous.window != args["window"]:
            return None
        context = f"Earlier user question: {previous.question}\n"
    return (
        "Answer using only evidence visible in the current window. "
        "If relevant, explain the next safe step. Do not perform actions or "
        "claim to have done anything. State uncertainty if evidence is missing.\n"
        f"{context}Current user question: {args['question']}"
    )


def remember(args: dict[str, Any], stop: threading.Event) -> bool:
    session = args["session"]
    if args["follow"]:
        return prompt(args) is not None and not stop.is_set()
    with _lock:
        if stop.is_set() or desktop_control_disabled() or len(_sessions) >= 64:
            return False
        timer = threading.Timer(60, _current, args=(session,))
        timer.daemon = True
        expires = time.monotonic() + 60
        timer.start()
        _sessions[session] = Context(args["window"], args["question"], expires, timer)
        return True
