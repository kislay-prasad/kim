"""Messaging by voice: type it, read it back, send only on an explicit yes."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from kim.server import kim_brain as brain  # noqa: E402
from kim.server import voice_messages  # noqa: E402


class FakeDesktop:
    """A chat app: a search box, one message box per chat, Enter sends."""

    def __init__(self):
        self.chats = {"Mom": "", "Office": ""}
        self.chat = "Office"
        self.focus_on = "composer"
        self.search = ""
        self.sent = []
        self.opened = []
        self.named = True  # the message box names the chat
        self.search_opens = True

    def open(self, app):
        self.opened.append(app)
        return "win"

    def current(self):
        return "win"

    def title(self, win):
        return "Chat app"

    def focus(self, win):
        return True

    def press(self, keys):
        if keys in ("ctrl+f", "ctrl+k", "ctrl+e"):
            if self.search_opens:
                self.focus_on, self.search = "search", ""
        elif keys == "enter":
            if self.focus_on == "search":
                match = [c for c in self.chats if self.search.lower() in c.lower()]
                if match:
                    self.chat = match[0]
                self.focus_on = "composer"
            elif self.chats[self.chat]:
                self.sent.append((self.chat, self.chats[self.chat]))
                self.chats[self.chat] = ""

    def type(self, text):
        assert "\n" not in text
        if self.focus_on == "search":
            self.search += text
        else:
            self.chats[self.chat] += text

    def _box(self):
        name = f"Type to {self.chat}" if self.named else "Type a message"
        return voice_messages.Box(name, True, False, self.chats[self.chat])

    def composer(self, win):
        return self._box()

    def click(self, box):
        self.focus_on = "composer"

    def focused(self):
        if self.focus_on == "search":
            return voice_messages.Box("Search or start a new chat", True, False, "")
        return self._box()


@pytest.fixture
def app(monkeypatch):
    fake = FakeDesktop()
    monkeypatch.setattr(voice_messages, "desktop", fake)
    monkeypatch.setattr(brain, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(brain, "_modules", lambda: (voice_messages,))
    monkeypatch.setattr(brain, "_DRAFTS", {})
    voice_messages._asked.clear()
    return fake


def say(text, conv="msg"):
    return brain.reply(conv, [{"role": "user", "content": text}], local_only=True)[0]


@pytest.mark.parametrize(
    "said",
    [
        "send a message to Mom on WhatsApp saying I'll be late",
        "Hey Kim, send a WhatsApp message to Mom saying I'll be late",
        "message Mom on WhatsApp saying I'll be late",
        "send Mom a message on WhatsApp saying I'll be late",
        "WhatsApp Mom saying I'll be late",
        "tell Mom on WhatsApp that I'll be late",
    ],
)
def test_message_is_typed_and_waits_for_send(app, said):
    reply = say(said)
    assert app.chats["Mom"] == "I'll be late"
    assert app.sent == []
    assert "Mom" in reply and "I'll be late" in reply and "send" in reply.lower()
    assert "Pressed send" in say("send")
    assert app.sent == [("Mom", "I'll be late")]


def test_cancel_leaves_it_unsent(app):
    say("message Mom on WhatsApp saying hi")
    assert "Not sent" in say("cancel")
    assert app.sent == []
    say("send")
    assert app.sent == []


def test_a_casual_ok_does_not_send(app):
    say("message Mom on WhatsApp saying hi")
    assert "Not sent" in say("ok")
    assert app.sent == []


def test_missing_words_are_asked_for(app):
    assert "What should" in say("send a message to Mom on WhatsApp")
    say("I am on my way")
    assert app.chats["Mom"] == "I am on my way"
    assert app.sent == []


def test_missing_app_is_asked_for(app):
    assert "Which app" in say("send a message to Mom saying hi")
    say("WhatsApp")
    assert app.chats["Mom"] == "hi"


def test_a_question_can_be_cancelled(app):
    say("send a message to Mom on WhatsApp")
    assert "Cancelled" in say("cancel")
    assert app.chats["Mom"] == ""


def test_wrong_chat_gets_nothing(app):
    reply = say("message Priya on WhatsApp saying hi")
    assert app.chats == {"Mom": "", "Office": ""} and app.sent == []
    assert "Priya" in reply


def test_search_that_does_not_open_types_and_sends_nothing(app):
    app.search_opens = False
    say("message Mom on WhatsApp saying hi")
    assert app.chats == {"Mom": "", "Office": ""} and app.sent == []


def test_unnamed_message_box_asks_the_owner_to_check(app):
    app.named = False
    assert "check the name" in say("message Mom on Teams saying hi").lower()


def test_existing_draft_is_not_mixed_in(app):
    app.chats["Mom"] = "half written"
    say("message Mom on WhatsApp saying hi")
    assert app.chats["Mom"] == "half written"


def test_changed_chat_or_text_is_not_sent(app):
    say("message Mom on WhatsApp saying hi")
    app.chat = "Office"
    assert "Not sent" in say("send")
    assert app.sent == []


def test_new_lines_never_reach_the_app(app):
    say("message Mom on WhatsApp saying one\ntwo")
    assert app.chats["Mom"] == "one two"


def test_message_in_the_open_chat(app):
    say("send a message here saying see you")
    assert app.chats["Office"] == "see you" and app.sent == []
    say("yes")
    assert app.sent == [("Office", "see you")]


def test_secrets_are_refused(app):
    say("message Mom on WhatsApp saying my password is hunter2abc")
    assert app.chats["Mom"] == "" and app.sent == []


def test_words_are_not_written_to_the_action_log(app, monkeypatch):
    rows = []
    monkeypatch.setattr(brain, "log_action", lambda *row: rows.append(row))
    say("message Mom on WhatsApp saying surprise party")
    say("send")
    assert rows and "surprise" not in str(rows) and "Mom" not in str(rows)


def test_disabled_desktop_refuses(app, monkeypatch):
    monkeypatch.setattr(brain, "desktop_control_enabled", lambda: False)
    say("message Mom on WhatsApp saying hi")
    assert app.opened == []
