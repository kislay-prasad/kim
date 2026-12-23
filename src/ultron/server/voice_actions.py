"""Spoken click, type, key and scroll commands, understood without a model.

Offline voice chat has no tool-calling model, so these phrases are matched in
code and handed to the existing desktop tools and their approval path.
"""

from __future__ import annotations

import re
from typing import Any

_APPS = (
    "notepad|chrome|edge|microsoft edge|word|excel|powerpoint|outlook|paint|"
    "vs code|vscode|file explorer|explorer|settings|calculator|terminal|whatsapp|"
    "teams|spotify|firefox"
)
_PREFIX = re.compile(r"(?:can you |could you |would you )?(?:please )?", re.I)
_IN_FIRST = re.compile(
    r"in (?P<app>[\w .+-]{2,40}?),? "
    r"(?P<rest>(?:click|double|right|type|press|scroll|what)\b.*)",
    re.I,
)
_IN_LAST = re.compile(rf"(?P<rest>.+?) (?:in|on) (?P<app>{_APPS})", re.I)
_CLICK = re.compile(
    r"(?P<kind>double[- ]?|right[- ]?)?click (?:on )?(?:the )?(?P<name>.+?)",
    re.I,
)
_PRESS_BUTTON = re.compile(r"(?:press|tap) (?:on )?(?:the )?(?P<name>.+?) button", re.I)
_TYPE = re.compile(r"type (?:out )?(?!of )(?P<text>.+)", re.I | re.S)
_PRESS = re.compile(r"press (?P<keys>.+)", re.I)
_SCROLL = re.compile(r"scroll (?P<way>up|down)", re.I)
_LOOK = re.compile(r"what can i click|(?:list|show) (?:the )?buttons", re.I)

_KEY_NAMES = {
    "ctrl", "shift", "alt", "win", "enter", "esc", "tab", "space", "backspace",
    "delete", "up", "down", "left", "right", "pageup", "pagedown", "home", "end",
    "insert", "printscreen", *(f"f{i}" for i in range(1, 13)),
}  # fmt: skip
_SPOKEN = (
    ("page up", "pageup"),
    ("page down", "pagedown"),
    ("print screen", "printscreen"),
    ("control", "ctrl"),
    ("windows", "win"),
    ("escape", "esc"),
    ("return", "enter"),
)

# Keys that send a message or run a command in many apps.
SUBMIT_KEYS = {"enter", "ctrl+enter"}


def _combo(spoken: str) -> str | None:
    text = spoken.lower()
    for said, key in _SPOKEN:
        text = re.sub(rf"\b{said}\b", key, text)
    keys = [k for k in re.split(r"[ +-]+", text) if k and k not in {"plus", "key"}]
    if not keys or not all(
        k in _KEY_NAMES or (len(k) == 1 and k.isalnum()) for k in keys
    ):
        return None
    return "+".join(keys)


def _action(text: str) -> tuple[str, dict[str, Any]] | None:
    if match := _TYPE.fullmatch(text):
        return "desktop_type", {"text": match["text"]}
    text = text.rstrip("?.! ")
    if _LOOK.fullmatch(text):
        return "desktop_elements", {}
    if match := _SCROLL.fullmatch(text):
        return "desktop_keys", {"keys": f"page{match['way'].lower()}"}
    if match := _PRESS_BUTTON.fullmatch(text):
        return "desktop_click", {"name": match["name"]}
    if match := _PRESS.fullmatch(text):
        keys = _combo(match["keys"])
        return ("desktop_keys", {"keys": keys}) if keys else None
    if match := _CLICK.fullmatch(text):
        args: dict[str, Any] = {
            "name": re.sub(r" (?:button|link|tab)$", "", match["name"], flags=re.I)
        }
        kind = (match["kind"] or "").lower()
        if kind.startswith("double"):
            args["double"] = True
        elif kind.startswith("right"):
            args["right"] = True
        return "desktop_click", args
    return None


def parse(said: str) -> tuple[str, dict[str, Any]] | None:
    """Return ``(desktop tool, arguments)`` for a direct command, else ``None``."""
    text = said.strip()
    text = text[_PREFIX.match(text).end() :]
    app = ""
    if match := _IN_FIRST.fullmatch(text):
        app, text = match["app"], match["rest"]
    elif not _TYPE.fullmatch(text):
        # "type ... in Chrome" is dictated text; say "in Chrome type ..." instead.
        if match := _IN_LAST.fullmatch(text.rstrip("?.! ")):
            app, text = match["app"], match["rest"]
    found = _action(text)
    if found and app:
        found[1]["app"] = app
    return found


def active_app() -> str:
    """Title of the window in front, or "" when it is KIM itself or unknown."""
    try:
        import uiautomation as auto

        from ultron.server import desktop_control

        with auto.UIAutomationInitializerInThread():
            window = desktop_control._window("")
            title = str(window.Name) if window else ""
    except Exception:
        return ""
    return "" if re.search(r"\b(?:kim|ultron)\b", title, re.I) else title
