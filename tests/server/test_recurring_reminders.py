"""Offline reminders with real SQLite and a simulated wall clock."""

from collections import deque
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


def test_local_calendar_approval_overlap_and_stale_cancel(say):
    add = "Add appointment design review tomorrow at 3 pm for 30 minutes"
    assert "15:00" in say(add)[0]
    say("cancel")
    assert "No appointments" in say("show calendar tomorrow")[0]
    assert say(add)[1]
    assert "Added local appointment 1" in say("confirm")[0]
    assert "design review" in say("List appointments tomorrow")[0]
    assert say("Add event sprint tomorrow at 15:20 for 20 minutes")[1]
    assert "overlaps" in say("yes")[0]
    assert say("Add event sprint tomorrow at 15:30 for 20 minutes")[1]
    assert "appointment 2" in say("yes")[0]
    assert say("cancel appointment 1")[1]
    with ultron_safety.db() as con:
        con.execute("UPDATE appointments SET title='revised' WHERE id=1")
    assert "changed" in say("yes")[0]
    assert "revised" in say("cancel appointment 1")[0]
    assert "cancelled" in say("yes")[0]
    assert "revised" not in say("list events tomorrow")[0]
    assert "design review" not in str(ultron_safety.recent_actions())


def test_local_calendar_refuses_bad_times_and_secret_titles(say):
    for task in (
        "meeting tomorrow at 15 pm for 30 minutes",
        "meeting tomorrow at 3 pm for 0 minutes",
        "meeting tomorrow at 11:45 pm for 30 minutes",
        "meeting 2020-02-31 at 3 pm for 30 minutes",
        "password: hunter2 tomorrow at 3 pm for 30 minutes",
    ):
        assert not say("schedule appointment " + task)[1]


def test_connected_calendar_requires_preview_for_read_and_browser(say, monkeypatch):
    from unittest.mock import Mock

    browser = Mock(return_value=True)
    events = Mock(return_value=[{"title": "review", "when": "today"}])
    monkeypatch.setattr(assistant_tools.webbrowser, "open", browser)
    monkeypatch.setattr(assistant_tools, "calendar_events", events)
    args = {"title": "A & B", "start": "2035-05-01 15:30"}
    for name in ("calendar_events", "add_calendar_event"):
        for approve in (False, True):
            ultron_brain._run_tool("reminder-test", name, args, "calendar")
            prompt = ultron_brain._DRAFTS["reminder-test"]["say"]
            assert "Google" in prompt
            if name == "calendar_events":
                events.assert_not_called()
            else:
                browser.assert_not_called()
                assert "A & B" in prompt
            say("yes" if approve else "cancel")
    assert "A%20%26%20B" in browser.call_args.args[0]
    assert browser.call_count == events.call_count == 1
    assert "A & B" not in str(ultron_safety.recent_actions())


def test_proposal_shows_free_intervals_without_sending_or_leaking_details(say):
    assert say("add event private meeting tomorrow at 9:15 am for 45 minutes")[1]
    say("yes")
    draft, pending = say(
        "draft a meeting proposal tomorrow for 30 minutes between 9 and 11"
    )
    assert not pending and "Unsent draft" in draft
    assert "10:00–10:30" in draft and "10:30–11:00" in draft
    assert "09:00–" not in draft and "private meeting" not in draft
    assert "UTC" in draft
    with ultron_safety.db() as con:
        assert con.execute("SELECT COUNT(*) FROM appointments").fetchone() == (1,)
    assert "10:30" not in str(ultron_safety.recent_actions())


def test_proposal_constraints_no_opening_and_bad_input(say):
    assert say("add appointment workshop tomorrow at 9 am for 480 minutes")[1]
    say("yes")
    assert "No suitable openings" in say("find free times tomorrow for 30 minutes")[0]
    for bad in ("between 11 and 9", "between 25 and 27", "between 9:61 and 11"):
        assert "Try" in say("find meeting times tomorrow for 30 minutes " + bad)[0]
    assert "Try" in say("draft a meeting proposal tomorrow for 0 minutes")[0]


def test_receipt_retries_order_and_stale_acknowledgement(say, monkeypatch):
    from types import SimpleNamespace

    say("remind me in ten minutes to stretch")
    say("yes")
    say("remind me in twenty minutes to walk")
    say("yes")
    reminder_schedule.collect_due(datetime.now() + timedelta(hours=1))
    clock = SimpleNamespace(time=lambda: 100)
    monkeypatch.setattr(reminder_schedule, "time", clock)
    (first,) = reminder_schedule.claim_notices()
    assert "stretch" in first["text"]
    assert not reminder_schedule.claim_notices()
    assert not reminder_schedule.acknowledge("0" * 48)
    clock.time = lambda: 161
    assert not reminder_schedule.acknowledge(first["receipt"])
    (retry,) = reminder_schedule.claim_notices()
    assert retry["text"] == first["text"]
    assert not reminder_schedule.acknowledge(first["receipt"])
    assert reminder_schedule.acknowledge(retry["receipt"])
    assert not reminder_schedule.acknowledge(retry["receipt"])
    (second,) = reminder_schedule.claim_notices()
    assert "walk" in second["text"]
    clock.time = lambda: 10
    (recovered,) = reminder_schedule.claim_notices()
    assert not reminder_schedule.acknowledge(second["receipt"])
    assert reminder_schedule.acknowledge(recovered["receipt"])
    assert not reminder_schedule.claim_notices()


@pytest.mark.parametrize("with_brief", [False, True])
def test_receipt_requires_local_origin_and_active_listener(
    say, monkeypatch, with_brief
):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import sentinel_mode, social_drafts

    monkeypatch.setattr(sentinel_mode, "look", lambda: "orb")
    monkeypatch.setattr(social_drafts, "take_reviews", lambda: [])
    monkeypatch.setattr(assistant_tools, "_HUD_LISTENING", {"at": 0})
    monkeypatch.setattr(assistant_tools, "_EVENTS", deque(maxlen=50))
    say("remind me in ten minutes to stretch")
    say("yes")
    reminder_schedule.collect_due(datetime.now() + timedelta(hours=1))
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    if with_brief:
        assistant_tools.push_event("brief", "Morning brief ready")
    path = "/v1/ultron/events"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        for query in ("?client=hud", "?client=unknown&listening=true"):
            assert not client.get(path + query).json()["events"]
        events = client.get(path + "?client=hud&listening=1").json()["events"]
        if with_brief:
            event, brief = events
            assert brief["kind"] == "brief" and brief["text"] == "Morning brief ready"
        else:
            (event,) = events
        assert not client.get(path + "?client=hud&listening=1").json()["events"]
        assert not client.get(path + "?client=desktop").json()["events"]
        payload = {"receipt": event["receipt"]}
        ack = path + "/received"
        assert (
            client.post(
                ack, json=payload, headers={"Origin": "https://example.org"}
            ).status_code
            == 403
        )
        assert client.post(ack, json={"receipt": "bad"}).status_code == 422
        assert client.post(ack, json=payload).json() == {"received": True}
        assert client.post(ack, json=payload).json() == {"received": False}
        assert not reminder_schedule.claim_notices()


def test_reminder_worker_lives_only_during_server_lifespan(monkeypatch, tmp_path):
    import threading
    from unittest.mock import Mock

    from fastapi.testclient import TestClient

    from ultron.server import app_tracker
    from ultron.server.app import create_app

    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "worker.sqlite")
    monkeypatch.setenv("ULTRON_BRIEF_TIME", "")
    monkeypatch.setattr(app_tracker, "start", lambda: None)
    started = threading.Event()
    workers = []

    def collect(now):
        workers.append(threading.current_thread())
        started.set()

    monkeypatch.setattr(reminder_schedule, "collect_due", collect)
    app = create_app(Mock(), "test")
    assert not workers
    for _ in range(2):
        started.clear()
        with TestClient(app):
            assert started.wait(3)
            assert workers[-1].is_alive()
        assert not workers[-1].is_alive()
    assert len(workers) == 2
    assert workers[0] is not workers[1]
