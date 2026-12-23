"""Timers, alarms, websites and typed chat commands work without a model."""

from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import (  # noqa: E402
    app_tracker,
    assistant_tools,
    pc_control,
    reminder_schedule,
    ultron_brain,
    ultron_safety,
    voice_quick,
)


@pytest.fixture
def kim(tmp_path, monkeypatch):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "kim.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (pc_control, assistant_tools))
    browser = Mock()
    monkeypatch.setattr(pc_control.webbrowser, "open", browser)
    monkeypatch.setattr(ultron_brain, "_local", lambda *a, **k: iter(["model chat"]))

    def say(text, conv="kim"):
        return ultron_brain.reply(conv, [{"role": "user", "content": text}])

    say.browser = browser
    return say


def reminders():
    with ultron_safety.db() as con:
        return con.execute(
            "SELECT text,due FROM reminders WHERE done=0 ORDER BY due"
        ).fetchall()


@pytest.mark.parametrize(
    "said,seconds",
    [
        ("set a timer for 1 minute", 60),
        ("Set timer for one minute.", 60),
        ("timer 5 minutes", 300),
        ("set a 1 minute timer", 60),
        ("start a timer for 30 seconds", 30),
        ("set a timer for an hour", 3600),
        ("remind me in one minute", 60),
        ("remind me after 2 minutes", 120),
    ],
)
def test_timers_start_at_once(kim, said, seconds):
    reply, pending = kim(said)
    assert not pending and "Timer set" in reply
    ((text, due),) = reminders()
    assert text.startswith("Timer")
    assert due == pytest.approx(datetime.now().timestamp() + seconds, abs=5)


@pytest.mark.parametrize(
    "said",
    [
        "remind me after 1 minute to drink water",
        "remind me to drink water in 1 minute",
    ],
)
def test_reminders_with_a_task_still_ask_first(kim, said):
    reply, pending = kim(said)
    assert pending and "drink water" in reply and reminders() == []
    kim("yes")
    assert reminders()[0][0] == "drink water"


def test_alarm_at_a_clock_time(kim):
    reply, pending = kim("set an alarm for 7:00 am")
    assert not pending and "Alarm set" in reply
    due = datetime.fromtimestamp(reminders()[0][1])
    assert (due.hour, due.minute) == (7, 0)
    assert timedelta(0) < due - datetime.now() <= timedelta(days=1)
    assert "AM or PM" in kim("set an alarm for 7")[0]


def test_cancel_timer(kim):
    kim("set a timer for 5 minutes")
    assert "cancelled" in kim("cancel the timer")[0].lower()
    assert reminders() == []


@pytest.mark.parametrize(
    "said,url",
    [
        ("open youtube", "https://youtube.com"),
        ("open Gmail", "https://mail.google.com"),
        ("search google for weather in Pune", "weather+in+Pune"),
        ("search youtube for old songs", "search_query=old+songs"),
    ],
)
def test_websites_open_in_the_browser(kim, said, url):
    kim(said)
    assert url in kim.browser.call_args.args[0]


def test_ordinary_talk_still_reaches_the_model(kim):
    for said in ("what is a timer", "how do alarms work", "tell me about youtube"):
        assert voice_quick.run("kim", said) is None
        assert kim(said)[0] == "model chat"


def test_due_timer_is_delivered_even_when_you_are_not_typing(kim, monkeypatch):
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
    kim("set a timer for 1 minute")
    reminder_schedule.collect_due(datetime.now() + timedelta(seconds=61))
    events = reminder_schedule.claim_notices()
    assert events and "Timer" in events[0]["text"]


@pytest.fixture
def api(kim, monkeypatch):
    monkeypatch.setattr(ultron_brain, "_check", lambda *a, **k: None)
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
    # Another test's listening voice screen would otherwise keep the events.
    monkeypatch.setattr(assistant_tools, "_HUD_LISTENING", {"at": 0.0})
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    return TestClient(app)


def command(api, text, preview=None):
    body = {
        "conversation_id": "chat-1",
        "messages": [{"role": "user", "content": text}],
        "preview_id": preview,
    }
    return api.post("/v1/ultron/command", json=body).json()


def test_typed_chat_runs_commands_and_leaves_talk_to_the_model(api):
    done = command(api, "set a timer for 1 minute")
    assert done["handled"] and "Timer set" in done["text"]
    assert command(api, "how are you today") == {
        "handled": False,
        "text": "",
        "preview_id": None,
    }


def test_typed_yes_needs_the_matching_preview(api):
    asked = command(api, "remind me in 1 minute to stretch")
    assert asked["preview_id"] and reminders() == []
    command(api, "yes", "wrong")
    assert reminders() == []
    asked = command(api, "remind me in 1 minute to stretch")
    command(api, "yes", asked["preview_id"])
    assert reminders()[0][0] == "stretch"


def test_app_window_receives_due_timers(api):
    command(api, "set a timer for 1 minute")
    reminder_schedule.collect_due(datetime.now() + timedelta(seconds=61))
    events = api.get("/v1/ultron/events?client=app").json()["events"]
    assert events and "Timer" in events[0]["text"]
