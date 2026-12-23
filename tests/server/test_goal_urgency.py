"""Goal due dates and urgency order, with real SQLite in isolated state."""

from datetime import date, timedelta

import pytest

pytest.importorskip("fastapi")
from ultron.server import goal_briefing, ultron_brain, ultron_safety  # noqa: E402

from . import test_goal_briefing  # noqa: E402

say = test_goal_briefing.say
TODAY = date(2026, 12, 23)  # a Wednesday


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(goal_briefing, "_today", lambda: TODAY)


def add(say, *titles):
    for title in titles:
        say(f"add a goal to {title}")
        say("yes")


def due(say, number, when):
    reply, pending = say(f"set goal {number} due date to {when}")
    assert pending, reply
    say("yes")
    return reply


@pytest.mark.parametrize(
    "spoken,expected",
    [
        ("today", TODAY),
        ("tomorrow.", TODAY + timedelta(days=1)),
        ("Friday", date(2026, 12, 25)),
        ("next Wednesday", date(2026, 12, 30)),
        ("2027-02-03", date(2027, 2, 3)),
        ("5 January", date(2027, 1, 5)),
        ("January 5th", date(2027, 1, 5)),
        ("31 December 2026", date(2026, 12, 31)),
    ],
)
def test_spoken_dates(spoken, expected):
    assert goal_briefing.parse_due(spoken) == expected


@pytest.mark.parametrize("spoken", ["soon", "31 February", "2026-13-01", "5"])
def test_unclear_dates_are_not_guessed(spoken):
    assert goal_briefing.parse_due(spoken) is None


def test_confirmation_reads_the_full_date(say):
    add(say, "file taxes")
    assert "Friday 25 December 2026" in due(say, 1, "Friday")


def test_active_goals_are_read_most_urgent_first(say):
    add(say, "learn guitar", "file taxes", "renew passport", "pay rent")
    due(say, 2, "Friday")
    due(say, 3, "2026-12-20")
    due(say, 4, "today")
    heard = say("list active goals")[0]
    order = [heard.index(t) for t in ("renew passport", "pay rent", "file taxes")]
    assert order == sorted(order)
    assert "Overdue since Sunday 20 December" in heard and "Due today" in heard
    assert "learn guitar" not in heard and "after goal 2" in heard
    assert "learn guitar" in say("read active goals after goal 2")[0]
    brief = say("morning brief")[0]
    assert brief.index("renew passport") < brief.index("pay rent")


def test_focus_suggestion_picks_the_urgent_goal(say):
    add(say, "learn guitar", "file taxes")
    say("set goal 1 next step to tune it")
    say("yes")
    due(say, 2, "tomorrow")
    heard = say("what should I work on")[0]
    assert "file taxes" in heard and "Due tomorrow" in heard


def test_due_date_can_be_cleared_and_goes_with_the_goal(say):
    add(say, "file taxes")
    due(say, 1, "Friday")
    assert say("set goal 1 due date to none")[1]
    say("yes")
    assert "Due" not in say("list active goals")[0]
    due(say, 1, "Friday")
    say("delete goal 1")
    say("yes")
    with ultron_safety.db() as con:
        assert con.execute("SELECT COUNT(*) FROM goal_due").fetchone()[0] == 0


def test_a_date_that_is_not_understood_asks_again(say):
    add(say, "file taxes")
    reply, pending = say("set goal 1 due date to soonish")
    assert not pending and "date" in reply.lower()


def test_removed_cursor_among_dated_goals_restarts_instead_of_skipping(say):
    add(say, "a one", "b two", "c three", "d four")
    for number in (1, 2, 3, 4):
        due(say, number, "Friday")
    say("delete goal 3")
    say("yes")
    heard = say("read active goals after goal 3")[0]
    assert "list active goals" in heard.lower()
    assert ultron_brain._DRAFTS == {}
