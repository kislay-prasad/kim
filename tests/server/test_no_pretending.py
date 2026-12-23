"""KIM never lets the chat model claim an action that nothing performed."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from kim.server import kim_brain, voice_quick, windows_apps  # noqa: E402


@pytest.mark.parametrize(
    "said",
    [
        "remind me to call mom at 5 pm",
        "set reminder for tomorrow 9am",
        "turn off wifi",
        "hey kim, turn on bluetooth",
        "call mom",
        "delete the file test",
        "alarm lagao",
    ],
)
def test_an_action_kim_cannot_do_is_admitted(monkeypatch, said):
    monkeypatch.setattr(kim_brain, "_local", lambda *a: pytest.fail("model asked"))
    reply = "".join(
        part
        for part in kim_brain.reply_events(
            "honest", [{"role": "user", "content": said}], commands_only=True
        )
        if isinstance(part, str)
    )
    assert reply.startswith("I didn't do that")


@pytest.mark.parametrize(
    "said",
    [
        "tell me a joke",
        "what is a good egg timer",
        "write an email asking for leave",
        "how do I turn off wifi on a phone",
        "set out the pros and cons of electric cars",
    ],
)
def test_questions_and_writing_still_reach_the_model(said):
    assert not kim_brain._asks_for_action(said)


@pytest.fixture
def saved(monkeypatch):
    rows = []
    monkeypatch.setattr(voice_quick, "_save", lambda *row: rows.append(row[:2]))
    return rows


@pytest.mark.parametrize(
    "said,label",
    [
        ("countdown 5 minutes", "5 minutes"),
        ("start a 2 minute countdown", "2 minutes"),
        ("wake me in 10 minutes", "10 minutes"),
        ("timer 5", "5 minutes"),
        ("5 min ka timer", "5 minutes"),
        ("ek minute ka timer lagao", "1 minute"),
        ("i need a timer for 5 minutes", "5 minutes"),
        ("put a timer on for five minutes", "5 minutes"),
        ("set me a timer for 5 minutes", "5 minutes"),
    ],
)
def test_more_ways_to_ask_for_a_timer(saved, said, label):
    assert voice_quick.run("t", said) == f"Timer set for {label}."
    assert saved == [("Timer", label)]


@pytest.mark.parametrize(
    "said",
    [
        "can you open calculator for me",
        "please open the calculator",
        "open calculator please",
    ],
)
def test_polite_words_are_not_part_of_the_app_name(said):
    assert windows_apps.requested(said) == "calculator"


@pytest.mark.parametrize("said", ["turn up the volume", "turn the volume down"])
def test_volume_said_the_other_way_round(said):
    reply = kim_brain._instant("vol", said)
    kim_brain._DRAFTS.clear()
    assert reply and "volume" in reply.lower()
