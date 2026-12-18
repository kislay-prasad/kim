"""Offline reminders with real SQLite and a simulated wall clock."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

pytest.importorskip("fastapi")
from ultron.server import (
    assistant_tools,
    reminder_schedule,
    ultron_brain,
    ultron_safety,
)  # noqa: E402


@pytest.fixture
def say(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "test.sqlite")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))

    def offline(*a, **kwargs):
        pytest.fail("Unexpected network call")

    for method in ("_local", "_prefetch", "_chat_stream"):
        monkeypatch.setattr(ultron_brain, method, offline)
    monkeypatch.setattr(assistant_tools.httpx, "post", offline)

    def send(text):
        return ultron_brain.reply("reminder-test", [{"role": "user", "content": text}])

    return send


def test_weekday_series_survives_reopening_and_catches_up_once(say):
    prompt, pending = say("Hey Kim, remind me every weekday at 9:15 AM to review plans")
    assert pending and "09:15" in prompt
    with ultron_safety.db() as con:
        assert not con.execute("SELECT * FROM reminders").fetchall()
    assert "Reminder set" in say("yes")[0]
    assert "every weekday" in say("list reminders")[0]
    with ultron_safety.db() as con:
        due = datetime.fromtimestamp(
            con.execute("SELECT due FROM reminders").fetchone()[0]
        )
    assert due.weekday() < 5
    friday = due + timedelta(days=4 - due.weekday() + 14)
    reminder_schedule.collect_due(friday)
    reminder_schedule.collect_due(friday)
    with ultron_safety.db() as con:
        next_due = con.execute("SELECT due FROM reminders WHERE done=0").fetchone()[0]
    assert datetime.fromtimestamp(next_due) == friday + timedelta(days=3)
    assert [e["text"] for e in reminder_schedule.take_notices()] == [
        "Reminder: review plans"
    ]
    assert not reminder_schedule.take_notices()
    assert "review plans" not in str(ultron_safety.recent_actions())


def test_exact_cancel_confirm_and_stale_preview(say):
    for command in (
        "remind me every Monday at 5 pm to read",
        "remind me in ten minutes to read",
    ):
        assert say(command)[1]
        assert "Reminder set" in say("confirm")[0]
    assert not say("cancel reminder %")[1]
    assert "all future" in say("cancel reminder 1")[0]
    say("no")
    assert "Reminder 1" in say("list reminders")[0]
    assert say("cancel reminder 2")[1]
    reminder_schedule.collect_due(datetime.now() + timedelta(minutes=11))
    assert "already fired" in say("yes")[0]
    assert len(reminder_schedule.take_notices()) == 1
    assert say("cancel reminder 1")[1]
    assert "cancelled" in say("yes")[0]
    assert "no upcoming" in say("list my reminders")[0]
    assert "to read" not in str(ultron_safety.recent_actions())


def test_invalid_recurrence_never_touches_a_model(say):
    for command in (
        "remind me daily at 13 pm to leave",
        "remind me every day at 25:00 to leave",
        "remind me every day",
    ):
        assert not say(command)[1]


def test_dst_gap_and_fold():
    try:
        zone = ZoneInfo("America/New_York")
    except ZoneInfoNotFoundError:
        pytest.skip("No timezone database")
    gap = datetime(2026, 3, 7, 12, tzinfo=zone)
    assert reminder_schedule.next_time(gap, "day", 2, 30) == datetime(
        2026, 3, 9, 2, 30, tzinfo=zone
    )
    fold = datetime(2026, 11, 1, 1, 30, fold=0, tzinfo=zone)
    assert reminder_schedule.next_time(fold, "day", 1, 30) == datetime(
        2026, 11, 2, 1, 30, tzinfo=zone
    )
