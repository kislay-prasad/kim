"""Timers are set however they are said, never handed to the chat model."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from kim.server import voice_quick  # noqa: E402


@pytest.fixture
def saved(monkeypatch):
    rows = []
    monkeypatch.setattr(voice_quick, "_save", lambda *row: rows.append(row[:2]))
    return rows


@pytest.mark.parametrize(
    "said,label",
    [
        ("set 5 min timer", "5 minutes"),
        ("set a 5 mins timer", "5 minutes"),
        ("set timer 5 min", "5 minutes"),
        ("set a timer for 30 sec", "30 seconds"),
        ("set a timer for 2 hrs", "2 hours"),
        ("5 minute timer", "5 minutes"),
        ("timer for 10min", "10 minutes"),
        ("can you set a timer for 5 minutes please", "5 minutes"),
        ("remind me in 5 min", "5 minutes"),
        ("set a timer for one minute", "1 minute"),
    ],
)
def test_timer_is_set(saved, said, label):
    assert voice_quick.run("t", said) == f"Timer set for {label}."
    assert saved == [("Timer", label)]


def test_reminder_with_short_units_keeps_its_task():
    assert voice_quick.with_task("remind me in 5 min to stretch") == ("stretch", 5)
    assert voice_quick.with_task("remind me to stretch in 2 hrs") == ("stretch", 120)


def test_an_unclear_timer_is_asked_again_not_refused(saved):
    reply = voice_quick.run("t", "set a timer for a bit")
    assert "set a timer for 5 minutes" in reply and saved == []


def test_ordinary_talk_is_left_alone(saved):
    assert voice_quick.run("t", "what is a good egg timer") is None


@pytest.mark.parametrize(
    "said", ["Timer set for 5 minutes", "Alarm set for 7:00 AM tomorrow."]
)
def test_its_own_confirmation_sets_nothing_and_skips_the_model(saved, said):
    reply = voice_quick.run("t", said)
    assert reply.startswith("That sounded like my own confirmation")
    assert saved == []
