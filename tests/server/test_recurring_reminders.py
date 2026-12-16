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


def test_summary_requires_approval_and_keeps_reminders(say, monkeypatch):
    from unittest.mock import Mock

    from ultron.server import voice_notifications as notices

    now = datetime.now()
    with ultron_safety.db() as con:
        con.execute(
            "INSERT INTO reminders(due, text) VALUES (?,?)",
            (now.timestamp(), "check supplies"),
        )
    reminder_schedule.collect_due(now)
    read = Mock(return_value=None)
    monkeypatch.setattr(notices, "_read_windows", read)
    assert say("Hey Kim, what did I miss?")[1]
    say("cancel")
    read.assert_not_called()
    assert say("summarise my notifications")[1]
    response = say("confirm")[0]
    assert "unavailable" in response and "check supplies" in response
    read.assert_called_once()
    assert "check supplies" not in str(ultron_safety.recent_actions())
    assert len(reminder_schedule.take_notices()) == 1


def test_voice_summary_ranks_filters_and_limits(say, monkeypatch):
    from ultron.server import voice_notifications as notices

    now = datetime.now().timestamp()
    items = [
        notices.Notice("Meeting today", now - 40),
        notices.Notice("Urgent review", now - 70),
        notices.Notice("Verification code 123456", now - 1),
        notices.Notice("Expired", now - 86401),
        notices.Notice("Future", now + 100),
        notices.Notice("Private token", now - 5),
        *[notices.Notice(f"Update {n}", now - n) for n in range(5)],
    ]
    monkeypatch.setattr(notices, "_read_windows", lambda: items)
    assert say("read my recent notifications")[1]
    answer = say("yes")[0]
    assert "7 available, 2 hidden" in answer and "2 more omitted" in answer
    assert answer.index("Urgent") < answer.index("Meeting") < answer.index("Update 0")
    assert "Update 2" in answer and "Update 3" not in answer
    for text in ("123456", "Private token", "Expired", "Future"):
        assert text not in answer
    assert "Urgent review" not in str(ultron_safety.recent_actions())


def test_windows_notification_projection_imports():
    import sys

    if sys.platform != "win32":
        pytest.skip("Requires the Windows desktop extra")
    from winrt.windows.ui.notifications import NotificationKinds
    from winrt.windows.ui.notifications.management import (
        UserNotificationListener,
        UserNotificationListenerAccessStatus,
    )

    assert NotificationKinds.TOAST
    assert UserNotificationListenerAccessStatus.ALLOWED
    assert callable(UserNotificationListener.get_notifications_async)
