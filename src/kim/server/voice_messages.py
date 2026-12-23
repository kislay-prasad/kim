"""Send chat messages by voice, only after the owner hears them back.

KIM types the message and reads it back. Enter is pressed only after an
explicit "send" or "yes", and only if the same message box still holds the same
words. If KIM cannot tell where it is typing, it stops.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any, NamedTuple

from kim.server.kim_safety import desktop_control_disabled, looks_secret


class App(NamedTuple):
    label: str
    name: str  # as listed in the Start menu
    search: str  # keys that open chat search; "" when the owner opens the chat
    choose: tuple[str, ...] = ("enter",)
    web: str = ""


APPS = {
    "whatsapp": App("WhatsApp", "whatsapp", "ctrl+f", ("down", "enter")),
    "teams": App("Teams", "microsoft teams", "ctrl+e", ("down", "enter")),
    "telegram": App("Telegram", "telegram", "ctrl+f", ("down", "enter")),
    "slack": App("Slack", "slack", "ctrl+k"),
    "discord": App("Discord", "discord", "ctrl+k"),
    "signal": App("Signal", "signal", "ctrl+f", ("down", "enter")),
    "instagram": App(
        "Instagram", "instagram", "", web="https://www.instagram.com/direct/inbox/"
    ),
    "messenger": App(
        "Messenger", "messenger", "", web="https://www.messenger.com/"
    ),
    "skype": App("Skype", "skype", ""),
}  # fmt: skip


class Box(NamedTuple):
    name: str
    edit: bool
    password: bool
    value: str | None  # None when Windows cannot read it


_APP = (
    r"(?P<app>what'?s ?app|microsoft teams|teams|telegram|slack|discord|signal|"
    r"instagram|insta|messenger|skype)"
)
_TO = r"(?P<to>[\w.'-]+(?: [\w.'-]+){0,3}?)"
_BODY = r"(?:,? (?:saying|that says|saying that|that) (?P<body>.+))?"
_PATTERNS = tuple(
    re.compile(pattern, re.I | re.S)
    for pattern in (
        rf"(?:send )?(?:a )?(?:message|text) (?:to )?{_TO}"
        rf"(?: (?:on|in|via) {_APP})?{_BODY}",
        rf"send (?:a )?{_APP}(?: message)?(?: to {_TO})?{_BODY}",
        rf"send {_TO} a (?:{_APP} )?(?:message|text)"
        rf"(?: (?:on|in|via) (?P<app2>[a-z' ]+?))?{_BODY}",
        rf"{_APP} {_TO}{_BODY}",
        rf"tell {_TO} on {_APP}{_BODY}",
    )
)  # fmt: skip
_HERE = re.compile(
    r"(?:send|type) (?:a )?message (?:here|in this chat)"
    r"(?:,? (?:saying|that says|that) (?P<body>.+))?",
    re.I | re.S,
)
_COMPOSER = re.compile(
    r"(?:type (?:a )?(?:new )?message|type to|message\b|write a message|reply\b)", re.I
)
_SEARCH_BOX = re.compile(r"search|find|jump to|go to|switcher", re.I)
# Labels that name nobody.
_GENERIC = re.compile(
    r"(?:type (?:a )?(?:new )?message|write a message|message|reply)[ .…]*", re.I
)
YES = re.compile(
    r"\s*(?:yes|yeah|send|send it|send now|yes send(?: it)?|confirm|go ahead|"
    r"haan bhej do|bhej do)[\s.!,]*(?:please|kim)?[\s.!]*",
    re.I,
)
_STOP = re.compile(r"\s*(?:cancel|stop|never ?mind|no|forget it)\b.*", re.I)
_ASK_TTL = 90

NAMES = {"send_message"}
TOOLS: list[dict[str, Any]] = []
# Half-finished requests: conversation -> (expiry, what we have so far).
_asked: dict[str, tuple[float, dict[str, str]]] = {}


def _app_key(spoken: str) -> str:
    key = re.sub(r"[' ]", "", spoken.lower())
    return {"microsoftteams": "teams", "insta": "instagram"}.get(key, key)


def parse(text: str) -> dict[str, str] | None:
    """``to``, ``app`` and ``body`` of a messaging command, blank when unsaid."""
    text = text.strip()
    if match := _HERE.fullmatch(text):
        return {"to": "", "app": "here", "body": (match["body"] or "").strip()}
    for pattern in _PATTERNS:
        if not (match := pattern.fullmatch(text.rstrip("?"))):
            continue
        found = match.groupdict()
        app = _app_key(found.get("app") or found.get("app2") or "")
        to = (found.get("to") or "").strip()
        if (app and app not in APPS) or to.lower() in {"me", "a", "the", "my", "it"}:
            continue
        return {"to": to, "app": app, "body": (found.get("body") or "").strip()}
    return None


def follow_up(conv: str, said: str, parsed: dict[str, str] | None) -> Any:
    """Fill in an earlier question. Returns the request, a reply, or None."""
    expires, request = _asked.pop(conv, (0.0, {}))
    if parsed or time.monotonic() >= expires:
        return parsed
    if _STOP.fullmatch(said):
        return "Cancelled. Nothing was typed."
    said = said.strip()
    if not request["app"]:
        app = _app_key(said.rstrip(".!? "))
        if app not in APPS:
            return "I don't know that app. Nothing was typed."
        return {**request, "app": app}
    if not request["to"] and request["app"] != "here":
        return {**request, "to": said.rstrip(".!? ")}
    return {**request, "body": said}


def question(conv: str, request: dict[str, str]) -> str | None:
    """Ask for whatever is still missing."""
    if not request["app"]:
        ask = "Which app? WhatsApp, Teams, Telegram, Slack, Discord or Instagram?"
    elif not request["to"] and request["app"] != "here":
        ask = "Who is it for?"
    elif not request["body"]:
        ask = "What should it say?"
    else:
        return None
    _asked[conv] = (time.monotonic() + _ASK_TTL, request)
    return ask


class _Windows:
    """The real desktop, through Windows UI Automation."""

    def open(self, app: App) -> Any:
        from kim.server import desktop_control, pc_control, windows_apps

        want = app.label.lower()
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            win = desktop_control._window(want)
        if win is None:
            found = windows_apps.resolve(app.name, pc_control._ALIASES)
            if isinstance(found, windows_apps.App):
                windows_apps.launch(
                    {"name": app.name, "app": found}, pc_control._ALIASES
                )
            elif app.web:
                os.startfile(app.web)  # type: ignore[attr-defined]
            else:
                return None
        for _ in range(20):
            with auto.UIAutomationInitializerInThread():
                win = desktop_control._window(want)
            if win is not None:
                time.sleep(1.0)  # let the app finish drawing
                return win.NativeWindowHandle
            time.sleep(0.5)
        return None

    def current(self) -> Any:
        from kim.server import desktop_control, voice_actions

        title = voice_actions.active_app()
        if not title:
            return None
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            win = desktop_control._window(title)
            return win.NativeWindowHandle if win is not None else None

    def title(self, win: Any) -> str:
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            return auto.ControlFromHandle(win).Name

    def focus(self, win: Any) -> bool:
        from kim.server import desktop_control

        return desktop_control.focus(win)

    def press(self, keys: str) -> None:
        from kim.server import desktop_control

        desktop_control.press(keys)
        time.sleep(0.4)

    def type(self, text: str) -> None:
        from kim.server import desktop_control

        desktop_control.type_text(text)
        time.sleep(0.4)

    @staticmethod
    def _box(ctrl: Any) -> Box:
        try:
            value = ctrl.GetValuePattern().Value
        except Exception:
            value = None
        return Box(
            ctrl.Name or "",
            ctrl.ControlTypeName in {"EditControl", "DocumentControl"},
            bool(getattr(ctrl, "IsPassword", False)),
            value,
        )

    def composer(self, win: Any) -> Box | None:
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            for ctrl, _depth in auto.WalkControl(
                auto.ControlFromHandle(win), maxDepth=30
            ):
                if (
                    ctrl.ControlTypeName
                    in {"EditControl", "DocumentControl", "GroupControl"}
                    and _COMPOSER.match(ctrl.Name or "")
                    and not ctrl.IsOffscreen
                ):
                    self._found = ctrl.BoundingRectangle
                    return self._box(ctrl)
        return None

    def click(self, box: Box) -> None:
        from kim.server import desktop_control

        r = self._found
        desktop_control.click_at((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        time.sleep(0.3)

    def focused(self) -> Box | None:
        import uiautomation as auto

        with auto.UIAutomationInitializerInThread():
            ctrl = auto.GetFocusedControl()
            return self._box(ctrl) if ctrl is not None else None


desktop: Any = _Windows()


def _text(value: str | None) -> str:
    """A message box's words; an empty rich-text box reads as blank space."""
    return (value or "").replace("\ufeff", "").strip()


def _names(label: str, to: str) -> bool:
    return all(word in label.lower() for word in to.lower().split())


def run(name: str, args: dict[str, Any], said: str) -> Any:
    """Open the chat and type the message. Nothing is sent here."""
    if desktop_control_disabled():
        return "Windows desktop access is disabled."
    body = " ".join(str(args.get("body", "")).split())
    to = str(args.get("to", "")).strip()
    key = str(args.get("app", ""))
    app = APPS.get(key)
    if not body or len(body) > 1000 or not body.isprintable():
        return "Say a message of up to 1000 characters."
    if looks_secret(body):
        return "That looks like a password or code, so I won't send it."
    if key == "here":
        win = desktop.current()
        if win is None:
            return "Open the chat first, then ask again."
        label = "this chat"
    else:
        if app is None:
            return "I can't send messages with that app."
        label = app.label
        if not app.search:
            desktop.open(app)
            return (
                f"I opened {app.label}. Open the chat with {to}, then say: "
                "send a message here saying, and your words."
            )
        win = desktop.open(app)
        if win is None:
            return f"I couldn't open {app.label}. Is it installed?"
    if not desktop.focus(win):
        return f"Windows wouldn't let me switch to {label}. Nothing was typed."
    if app is not None:
        desktop.press(app.search)
        box = desktop.focused()
        # Without this check the name could go into an open chat and be sent.
        if not box or not box.edit or not _SEARCH_BOX.search(box.name):
            return (
                f"I couldn't open the search in {app.label}, so nothing was typed. "
                f"Open the chat with {to}, then say: send a message here."
            )
        desktop.type(to)
        time.sleep(0.6 if isinstance(desktop, _Windows) else 0)
        for keys in app.choose:
            desktop.press(keys)
    box = desktop.composer(win)
    if box is None or box.password:
        return f"I couldn't find the message box in {label}. Nothing was sent."
    named = not _GENERIC.fullmatch(box.name)
    if app is not None and named and not _names(box.name, to):
        return (
            f"I couldn't find a chat with {to} in {app.label}. Nothing was typed. "
            "Open the chat yourself, then say: send a message here."
        )
    if _text(box.value) not in {"", box.name.strip()}:
        return "There is already text in the message box. Nothing was added or sent."
    desktop.click(box)
    now = desktop.focused()
    if not now or not now.edit or now.password or now.name != box.name:
        return f"I couldn't click into the message box in {label}. Nothing was typed."
    desktop.type(body)
    where = f"to {to} in {label}" if app is not None else "in this chat"
    check = "" if app is not None and named else " Check the name on screen first."
    return {
        "confirm": (f"Typed {where}: {body}.{check} Say send to send it, or cancel."),
        "action": "send_message",
        "args": {
            "win": win,
            "title": desktop.title(win),
            "box": box.name,
            "body": body,
            "label": label,
        },
    }


def execute(action: str, args: dict[str, Any]) -> str:
    """Press Enter, if the reviewed message is still where it was typed."""
    win = args["win"]
    unsent = "Not sent. The chat or the text changed, so check it on screen."
    if desktop_control_disabled() or not desktop.focus(win):
        return "Not sent. I couldn't get back to the chat."
    box = desktop.composer(win)
    if box is None or box.name != args["box"] or desktop.title(win) != args["title"]:
        return unsent
    if box.value is not None and _text(box.value) != args["body"]:
        return unsent
    desktop.click(box)
    now = desktop.focused()
    if not now or now.name != args["box"]:
        return unsent
    desktop.press("enter")
    return f"Pressed send in {args['label']}. Check that it shows in the chat."
