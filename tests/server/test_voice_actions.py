"""Offline voice commands that click, type, press keys and scroll."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")

from ultron.server import ultron_brain as brain  # noqa: E402
from ultron.server import voice_actions  # noqa: E402


@pytest.mark.parametrize(
    "said,tool,args",
    [
        ("click Save", "desktop_click", {"name": "Save"}),
        ("Click on the Save button.", "desktop_click", {"name": "Save"}),
        ("press the OK button", "desktop_click", {"name": "OK"}),
        ("double click Report", "desktop_click", {"name": "Report", "double": True}),
        ("right-click Report", "desktop_click", {"name": "Report", "right": True}),
        ("click Save in Notepad", "desktop_click", {"name": "Save", "app": "Notepad"}),
        ("in Paint, click Save", "desktop_click", {"name": "Save", "app": "Paint"}),
        ("click Sign in", "desktop_click", {"name": "Sign in"}),
        ("type Hello there", "desktop_type", {"text": "Hello there"}),
        (
            "in Notepad type see you in Chrome",
            "desktop_type",
            {"text": "see you in Chrome", "app": "Notepad"},
        ),
        ("press control s", "desktop_keys", {"keys": "ctrl+s"}),
        ("press Control Shift T.", "desktop_keys", {"keys": "ctrl+shift+t"}),
        ("press page down", "desktop_keys", {"keys": "pagedown"}),
        ("scroll up", "desktop_keys", {"keys": "pageup"}),
        (
            "scroll down in Chrome",
            "desktop_keys",
            {"keys": "pagedown", "app": "Chrome"},
        ),
        ("what can I click?", "desktop_elements", {}),
    ],
)
def test_spoken_commands_are_understood(said, tool, args):
    assert voice_actions.parse(said) == (tool, args)


@pytest.mark.parametrize(
    "said",
    [
        "what type of dog is that",
        "type of dog I should get",
        "press release about the launch",
        "click",
        "tell me about scrolls",
        "how do I press charges",
    ],
)
def test_ordinary_talk_is_not_an_action(said):
    assert voice_actions.parse(said) is None


@pytest.fixture
def desktop(monkeypatch):
    calls, done = [], []

    def run(name, args, said):
        calls.append((name, args))
        if name == "desktop_elements":
            return {
                "page": {
                    "window": "Untitled - Notepad",
                    "elements": [{"name": "Save", "type": "Button"}],
                }
            }
        if name == "desktop_click" and args["name"] == "Delete":
            return {
                "confirm": "Say yes to click Delete.",
                "action": "click",
                "args": args,
            }
        return f"Done {name}"

    fake = SimpleNamespace(
        __name__="ultron.server.desktop_control",
        NAMES={"desktop_click", "desktop_type", "desktop_keys", "desktop_elements"},
        run=run,
        execute=lambda action, args: done.append((action, args)) or f"Ran {action}",
    )
    monkeypatch.setattr(brain, "_modules", lambda: (fake,))
    monkeypatch.setattr(brain, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(voice_actions, "active_app", lambda: "Untitled - Notepad")
    monkeypatch.setattr(brain, "_DRAFTS", {})
    return SimpleNamespace(calls=calls, done=done)


def say(text, conv="voice-actions"):
    return brain.reply(conv, [{"role": "user", "content": text}], local_only=True)[0]


def test_click_runs_offline_against_the_window_in_front(desktop):
    assert say("click Save") == "Done desktop_click"
    assert desktop.calls == [
        ("desktop_click", {"name": "Save", "app": "Untitled - Notepad"})
    ]


def test_risky_click_waits_for_yes(desktop):
    assert "Say yes" in say("click Delete")
    assert desktop.done == []
    assert say("yes") == "Ran click"
    assert desktop.done[0][1]["app"] == "Untitled - Notepad"


def test_enter_can_send_so_it_waits_for_yes(desktop):
    assert "say yes" in say("press enter").lower()
    assert desktop.calls == [] and desktop.done == []
    say("yes")
    assert desktop.done == [("keys", {"keys": "enter", "app": "Untitled - Notepad"})]


def test_kim_window_in_front_asks_which_app(desktop, monkeypatch):
    monkeypatch.setattr(voice_actions, "active_app", lambda: "")
    assert "which app" in say("click Save").lower()
    assert desktop.calls == []


def test_what_can_i_click_reads_names(desktop):
    assert "Save" in say("what can I click")


def test_typed_words_are_not_written_to_the_action_log(desktop, monkeypatch):
    rows = []
    monkeypatch.setattr(brain, "log_action", lambda *row: rows.append(row))
    say("type my private sentence")
    assert rows and "private sentence" not in str(rows)


def test_restricted_mode_and_disabled_desktop_refuse(desktop, monkeypatch):
    say("switch to companion mode", conv="restricted")
    assert say("click Save", conv="restricted") == brain.voice_modes.DENIED
    monkeypatch.setattr(brain, "desktop_control_enabled", lambda: False)
    assert "disabled" in say("click Save")
    assert desktop.calls == []
