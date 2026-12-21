"""Read one approved UI Automation target without screenshots or inference."""

from __future__ import annotations

import re
import threading
import time
from typing import Any

from ultron.server import app_tracker, voice_highlight
from ultron.server.ultron_safety import desktop_control_disabled, looks_secret

_REQUESTS = {
    "selection": re.compile(
        r"(?:read (?:out )?(?:my selection|(?:the )?(?:selected|highlighted) text)"
        r"|what (?:have i selected|did i select|is selected|text is highlighted))",
        re.I,
    ),
    "focus": re.compile(
        r"(?:what (?:has focus|is focused|am i focused on)"
        r"|describe (?:the |this )?(?:focused |current )?(?:control|button|field))",
        re.I,
    ),
    "help": re.compile(
        r"(?:what does (?:this|the focused) (?:button|control|field) do"
        r"|read (?:the )?help (?:text )?for (?:this|the focused) control)",
        re.I,
    ),
}
_PURPOSE = {
    "selection": "selected text (up to 500 characters)",
    "focus": "focused control's type, label and availability",
    "help": "focused control's label and help text",
}


def request(text: str) -> str | None:
    return next(
        (key for key, pattern in _REQUESTS.items() if pattern.fullmatch(text)), None
    )


def preview(task: str) -> str | dict[str, Any]:
    try:
        window = voice_highlight._active()
        if not all(window):
            raise OSError
    except (AttributeError, OSError):
        return "I can't identify the active window. Nothing inspected."
    return {
        "action": "read_screen",
        "confirm": (
            f"Read aloud the {_PURPOSE[task]} in this window at confirmation? "
            "Local only, no screenshot. Keep focus here. Say yes or cancel."
        ),
        "args": {"scope": "accessibility", "task": task, "window": window},
    }


def _selection(control: Any) -> str:
    pattern = control.GetTextPattern()
    selected = pattern.GetSelection()
    if len(selected) != 1:
        raise ValueError
    span = selected[0]
    # Do not read a selection extending outside one visible range.
    if not any(
        span.CompareEndpoints(0, visible, 0) >= 0
        and span.CompareEndpoints(1, visible, 1) <= 0
        for visible in pattern.GetVisibleRanges()
    ):
        raise ValueError
    return _safe(span.GetText(501), 500)


def _safe(value: str, limit: int = 160) -> str:
    if not isinstance(value, str) or len(value) > limit or looks_secret(value):
        raise ValueError
    clean = " ".join(value.split())
    if not clean or not clean.isprintable() or looks_secret(clean):
        raise ValueError
    return clean


def _sample(
    auto: Any, window: tuple[int, int], task: str
) -> tuple[tuple[int, ...], str]:
    item = auto.GetFocusedControl()
    if (
        not item
        or item.IsPassword
        or item.IsOffscreen
        or not item.HasKeyboardFocus
        or item.ProcessId != window[1]
        or item.GetTopLevelControl().NativeWindowHandle != window[0]
    ):
        raise ValueError
    identity = tuple(item.GetRuntimeId())
    if not identity:
        raise ValueError
    if task == "selection":
        return identity, "Selected text reads: " + _selection(item)
    role = _safe(item.ControlTypeName.removesuffix("Control"))
    label = _safe(item.Name)
    result = f"Focused {role}: {label}."
    if task == "help":
        help_text = item.HelpText
        result += (
            " App help: " + _safe(help_text) if help_text else " No help text provided."
        )
    else:
        result += " Enabled." if item.IsEnabled else " Disabled."
    return identity, result


def read(args: dict[str, Any], stop: threading.Event) -> str:
    task, window = args.get("task"), args.get("window")
    if task not in _PURPOSE or set(args) != {
        "scope",
        "task",
        "window",
        "stop",
        "allowed",
    }:
        return "Accessibility scope unavailable. Ask again."
    started = time.monotonic()

    def current() -> bool:
        return (
            voice_highlight._active() == window
            and time.monotonic() - started < 4
            and not stop.is_set()
            and not desktop_control_disabled()
            and app_tracker.desktop_active()
            and args["allowed"]()
        )

    try:
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            if current():
                first = _sample(auto, window, task)
                if current() and _sample(auto, window, task) == first and current():
                    return first[1]
    except Exception:
        # COM failures may contain private data. Never fall back to capture.
        pass
    return "I could not verify a safe, visible target. Refocus and ask again."
