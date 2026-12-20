"""Offline reminders with real SQLite and a simulated wall clock."""

from collections import deque
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

pytest.importorskip("fastapi")
from ultron.server import (
    app_tracker,
    assistant_tools,
    reminder_schedule,
    ultron_brain,
    ultron_safety,
)  # noqa: E402


@pytest.fixture
def say(monkeypatch, tmp_path):
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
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

    monkeypatch.setattr(notices.app_tracker, "desktop_active", lambda: True)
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

    monkeypatch.setattr(notices.app_tracker, "desktop_active", lambda: True)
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


def test_spoken_guest_windows_intersect_without_sending_or_retaining(say, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("A spoken window must not access a connected calendar")

    monkeypatch.setattr(assistant_tools, "calendar_events", offline)
    monkeypatch.setattr(assistant_tools.webbrowser, "open", offline)
    assert say("Add appointment private visit tomorrow at 10:30 AM for 30 minutes")[1]
    assert "Added" in say("yes")[0]
    answer, pending = say(
        "Hey Kim, draft a meeting proposal tomorrow for thirty minutes "
        "between nine AM and two PM, they are free from ten AM to noon "
        "and another guest is free from ten thirty AM to one PM."
    )
    assert not pending and "Unsent draft" in answer
    assert "2 guest availability windows" in answer
    assert "No guest calendars checked" in answer
    assert "11:00–11:30, 11:30–12:00" in answer and answer.count("–") == 2
    assert "private visit" not in answer and "Nothing reserved or sent" in answer
    assert not ultron_brain._DRAFTS
    with ultron_safety.db() as con:
        assert con.execute("SELECT COUNT(*) FROM appointments").fetchone() == (1,)
    audit = str(ultron_safety.recent_actions())
    assert (
        "10:30" not in audit and "guest" not in audit and "private visit" not in audit
    )
    # The next request starts with its own constraints.
    assert "09:00–09:30" in say("Find free times tomorrow for 30 minutes")[0]


def test_punctuated_spoken_guest_request(say):
    answer, pending = say(
        "Draft a meeting proposal tomorrow for thirty minutes. "
        "They are free from ten AM to noon."
    )
    assert not pending and "Unsent draft" in answer
    assert "10:00–10:30" in answer and "09:00–" not in answer
    assert "Nothing reserved or sent" in answer


@pytest.mark.parametrize("pronoun", ["They're", "They’re", "They are"])
def test_guest_sentences_keep_all_constraints(say, pronoun):
    answer, pending = say(
        f"Find meeting times tomorrow for thirty minutes. {pronoun} free from "
        "ten a.m. to noon. Another guest is free from eleven a.m. to one p.m."
    )
    assert not pending and "2 guest availability windows" in answer
    assert "11:00–11:30, 11:30–12:00" in answer and answer.count("–") == 2
    assert "Nothing reserved or sent" in answer


@pytest.mark.parametrize(
    "extra",
    ["Send the invitation.", "Another guest is free from nine.", "Confirm."],
)
def test_guest_sentences_reject_unparsed_instructions(say, extra):
    answer, pending = say(
        "Draft a meeting proposal tomorrow for thirty minutes. "
        f"They are free from ten AM to noon. {extra}"
    )
    assert not pending and "one window" in answer and "Unsent draft" not in answer
    assert not ultron_brain._DRAFTS
    with ultron_safety.db() as con:
        assert con.execute("SELECT COUNT(*) FROM appointments").fetchone() == (0,)


def test_guest_window_respects_host_boundaries_and_exact_fit(say):
    answer, pending = say(
        "Find meeting times tomorrow for 45 minutes between 10:15 and 15:30 "
        "the guest is free from 09:30 to 11:00"
    )
    assert not pending and "1 guest availability window" in answer
    assert "10:15–11:00" in answer and answer.count("–") == 1


@pytest.mark.parametrize(
    "window",
    [
        "ten to noon",
        "ten AM to ten AM",
        "noon to nine AM",
        "10:20 to 25:30",
        "nine AM to eleven AM Pacific",
        "09:00 to 11:00 or 12:00 to 13:00",
        "09:00 to 11:00 and another guest is free from 09:00",
        "ten AM to noon and send it",
    ],
)
def test_invalid_guest_windows_never_fall_back_to_local_only(say, window):
    answer, pending = say(
        f"Draft a meeting proposal tomorrow for 30 minutes they are free from {window}"
    )
    assert not pending and "one window" in answer and "Unsent draft" not in answer


@pytest.mark.parametrize(
    "windows, expected",
    [
        ("08:00 to 09:00", "No shared window"),
        ("11:00 to 11:29", "No suitable openings"),
        (
            "10:00 to noon and another guest is free from noon to 14:00",
            "No shared window",
        ),
    ],
)
def test_guest_availability_never_widens_to_fit(say, windows, expected):
    answer, pending = say(
        f"Find times tomorrow for 30 minutes they are free from {windows}"
    )
    assert not pending and expected in answer and "Unsent draft" not in answer


def test_guest_proposal_obeys_voice_mode_before_calendar_read(say, monkeypatch):
    from ultron.server import voice_calendar, voice_modes

    monkeypatch.setattr(voice_modes, "_sessions", {"reminder-test": "companion"})
    monkeypatch.setattr(voice_calendar, "db", lambda: pytest.fail("Unexpected read"))
    answer, pending = say(
        "Find times tomorrow for 30 minutes they are free from ten AM to noon"
    )
    assert not pending and answer == voice_modes.DENIED


@pytest.mark.parametrize("shift", [None, 3600, -3600])
def test_guest_clock_change_blocks_proposal_before_read(say, monkeypatch, shift):
    from ultron.server import voice_calendar

    stamp = voice_calendar.stamp

    def changed(value):
        if value.hour == 10:
            if shift is None:
                raise ValueError("Missing or ambiguous time")
            return stamp(value) + shift
        return stamp(value)

    monkeypatch.setattr(voice_calendar, "stamp", changed)
    monkeypatch.setattr(voice_calendar, "db", lambda: pytest.fail("Unexpected read"))
    answer, pending = say(
        "Find times tomorrow for 30 minutes they are free from ten AM to noon"
    )
    assert not pending and "clock change" in answer and "Unsent draft" not in answer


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

        class Clock(datetime):
            @classmethod
            def now(cls):
                return datetime.now().replace(hour=9)

        monkeypatch.setattr(assistant_tools, "datetime", Clock)
        monkeypatch.setenv("ULTRON_BRIEF_TIME", "08:00")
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


@pytest.mark.parametrize(
    "spoken,hour,minute",
    [
        ("nine fifteen AM", 9, 15),
        ("seven thirty-five p.m.", 19, 35),
        ("twelve oh five am", 0, 5),
        ("twelve PM", 12, 0),
        ("noon", 12, 0),
        ("midnight", 0, 0),
        ("18:42", 18, 42),
    ],
)
def test_spoken_recurrence_preview_cancel_and_readback(say, spoken, hour, minute):
    command = f"Hey Kim, remind me every Friday at {spoken} to check supplies"
    prompt, pending = say(command)
    assert pending and f"{hour:02}:{minute:02}" in prompt
    say("cancel")
    assert "no upcoming" in say("list reminders")[0]
    assert say(command)[1]
    assert "Reminder set" in say("yes")[0]
    with ultron_safety.db() as con:
        assert con.execute(
            "SELECT pattern,hour,minute FROM reminder_schedule"
        ).fetchall() == [("friday", hour, minute)]
    assert "all future" in say("cancel reminder number one")[0]
    say("cancel")
    assert "every friday" in say("list reminders")[0]
    assert say("delete reminder one")[1]
    assert "cancelled" in say("yes")[0]
    assert "check supplies" not in str(ultron_safety.recent_actions())


def test_tomorrow_one_shot_reopens_and_fires_once(say):
    command = "Remind me tomorrow at four twenty five PM to send a card"
    expected = (datetime.now() + timedelta(days=1)).replace(
        hour=16, minute=25, second=0, microsecond=0
    )
    prompt, pending = say(command)
    assert pending and expected.strftime("%d %b %Y 16:25") in prompt
    say("cancel")
    assert "no upcoming" in say("list reminders")[0]
    assert say(command)[1]
    assert "Reminder set" in say("yes")[0]
    with ultron_safety.db() as con:
        assert con.execute("SELECT due FROM reminders").fetchone() == (
            expected.timestamp(),
        )
        assert not con.execute("SELECT * FROM reminder_schedule").fetchall()
    reminder_schedule.collect_due(expected - timedelta(seconds=1))
    assert not reminder_schedule.take_notices()
    reminder_schedule.collect_due(expected)
    reminder_schedule.collect_due(expected + timedelta(days=1))
    assert [e["text"] for e in reminder_schedule.take_notices()] == [
        "Reminder: send a card"
    ]
    assert "send a card" not in str(ultron_safety.recent_actions())


@pytest.mark.parametrize(
    "text",
    [
        "remind me tomorrow at eight to walk",
        "remind me today at midnight to run",
        "remind me tomorrow at nine sixty AM to walk",
        "remind me tomorrow at nine PM to password: hunter2",
        "remind me daily at one hundred pm to walk",
        "remind me every morning at nine AM to walk",
        "remind me in six hundred hours to read",
        "remind me in zero minutes to sleep",
        "cancel reminder one and two",
    ],
)
def test_unsafe_or_ambiguous_spoken_reminder_stays_local(say, text):
    assert not say(text)[1]
    with ultron_safety.db() as con:
        assert not con.execute("SELECT * FROM reminders").fetchall()


def test_spoken_interval_and_reminder_mode_change(say, monkeypatch):
    from ultron.server import voice_modes

    monkeypatch.setattr(voice_modes, "_sessions", {})
    command = "Remind me in twenty five minutes to stretch"
    assert say(command)[1]
    voice_modes.command("reminder-test", "companion mode")
    assert say("yes")[0] == voice_modes.DENIED
    voice_modes.clear("reminder-test")
    assert "no upcoming" in say("list reminders")[0]
    before = datetime.now()
    assert say(command)[1]
    assert "Reminder set" in say("yes")[0]
    with ultron_safety.db() as con:
        due = con.execute("SELECT due FROM reminders").fetchone()[0]
    assert (
        before + timedelta(minutes=25)
        <= datetime.fromtimestamp(due)
        <= datetime.now() + timedelta(minutes=25)
    )
    assert say("cancel reminder one")[1]
    voice_modes.command("reminder-test", "companion mode")
    assert say("yes")[0] == voice_modes.DENIED
    voice_modes.clear("reminder-test")
    assert "stretch" in say("list reminders")[0]


def test_relative_reminders_measure_elapsed_time_across_dst(monkeypatch):
    try:
        zone = ZoneInfo("America/New_York")
    except ZoneInfoNotFoundError:
        pytest.skip("No timezone database")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return start

        @classmethod
        def fromtimestamp(cls, stamp, tz=None):
            return datetime.fromtimestamp(stamp, zone)

    monkeypatch.setattr(assistant_tools, "datetime", Clock)
    for start in (
        datetime(2026, 3, 8, 1, 15, tzinfo=zone),
        datetime(2026, 11, 1, 0, 15, tzinfo=zone),
    ):
        due = assistant_tools._parse_when(None, 120)
        assert due is not None
        assert due.timestamp() - start.timestamp() == 7200


def test_one_shot_refuses_invalid_wall_time(say, monkeypatch):
    from ultron.server import voice_calendar

    def ambiguous(local):
        raise ValueError("ambiguous wall time")

    monkeypatch.setattr(voice_calendar, "stamp", ambiguous)
    response, pending = say("Remind me tomorrow at one thirty AM to stretch")
    assert "ambiguous" in response and not pending
    assert "no upcoming" in say("list reminders")[0]


def test_spoken_appointments_and_proposal_stay_local(say):
    request = (
        "Hey Kim, add appointment design review tomorrow "
        "at nine fifteen AM for forty-five minutes"
    )
    prompt, pending = say(request)
    assert pending and "09:15 to 10:00" in prompt
    say("cancel")
    assert "No appointments" in say("show calendar tomorrow")[0]
    assert say(request)[1]
    assert "Added local appointment 1" in say("yes")[0]
    draft, pending = say(
        "draft a meeting proposal tomorrow for thirty minutes "
        "between nine AM and eleven AM"
    )
    assert not pending and "Unsent draft" in draft
    assert "10:00–10:30" in draft and "10:30–11:00" in draft
    assert "09:00–" not in draft and "design review" not in draft
    assert say("cancel appointment number one")[1]
    say("cancel")
    assert "design review" in say("show calendar tomorrow")[0]
    assert say("cancel event one")[1]
    assert "cancelled" in say("yes")[0]
    assert "No appointments" in say("show calendar tomorrow")[0]
    assert "design review" not in str(ultron_safety.recent_actions())


def test_calendar_mode_is_rechecked_before_writing(say, monkeypatch):
    from ultron.server import voice_modes

    monkeypatch.setattr(voice_modes, "_sessions", {})
    command = "schedule event workshop tomorrow at 10 am for 15 minutes"
    assert say(command)[1]
    voice_modes.command("reminder-test", "companion mode")
    assert say("yes")[0] == voice_modes.DENIED
    voice_modes.clear("reminder-test")
    assert "No appointments" in say("show calendar tomorrow")[0]
    assert say(command)[1]
    assert "Added" in say("yes")[0]
    assert say("cancel appointment one")[1]
    voice_modes.command("reminder-test", "companion mode")
    assert say("yes")[0] == voice_modes.DENIED
    voice_modes.clear("reminder-test")
    assert "workshop" in say("show calendar tomorrow")[0]


@pytest.mark.parametrize(
    ("clock", "duration", "expected"),
    [
        ("noon", "twenty five", "12:00 to 12:25"),
        ("three oh five p.m.", "ten", "15:05 to 15:15"),
        ("12 am", "480", "00:00 to 08:00"),
        ("18:45", "one hundred", "18:45 to 20:25"),
    ],
)
def test_spoken_and_numeric_calendar_times(say, clock, duration, expected):
    prompt, pending = say(
        f"add event review tomorrow at {clock} for {duration} minutes"
    )
    assert pending and expected in prompt
    say("cancel")


def test_ambiguous_appointment_commands_are_refused(say):
    for value in (
        "nine",
        "one thirteen",
        "thirteen PM",
        "three oh ten PM",
        "eleven sixty AM",
    ):
        assert not say(f"add event visit tomorrow at {value} for ten minutes")[1]
    for length in ("zero", "one hundred ten", "ten or twenty", "12.5", "481"):
        assert not say(f"add event visit tomorrow at noon for {length} minutes")[1]
    assert not say("cancel appointment one and two")[1]
    for window in ("nine and noon", "noon and nine am", "9 am and 13 pm"):
        assert (
            "Try"
            in say("find free times tomorrow for twenty minutes between " + window)[0]
        )
    assert "No appointments" in say("show calendar tomorrow")[0]


_GOAL_COMMAND = "Remind me about the next step for goal one tomorrow at nine AM"


def _save_step(say):
    for command in ("add goal learn music", "set goal one next step to practice piano"):
        assert say(command)[1]
        say("yes")


def test_goal_reminder_requires_approval_and_delivers_reviewed_copy_once(say):
    _save_step(say)
    prompt, pending = say("Hey Kim, " + _GOAL_COMMAND + ".")
    assert pending
    assert all(s in prompt for s in ("Goal 1", "practice piano", "09:00", "copy"))
    say("cancel")
    assert "no upcoming" in say("list reminders")[0]
    assert say(_GOAL_COMMAND)[1]
    with ultron_safety.db() as con:
        assert not con.execute("SELECT * FROM reminders").fetchall()
    assert "Reminder set" in say("yes")[0]
    assert say("set goal one next step to learn scales")[1]
    say("yes")
    with ultron_safety.db() as con:
        due, task = con.execute("SELECT due,text FROM reminders").fetchone()
    assert task == "Goal 1, practice piano"
    assert datetime.fromtimestamp(due).hour == 9
    later = datetime.fromtimestamp(due) + timedelta(minutes=1)
    reminder_schedule.collect_due(later)
    reminder_schedule.collect_due(later)
    assert [n["text"] for n in reminder_schedule.take_notices()] == [
        "Reminder: Goal 1, practice piano"
    ]
    assert "practice piano" not in str(ultron_safety.recent_actions())


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE goals SET revision=revision+1",
        "UPDATE goals SET next_step='changed'",
        "UPDATE goals SET progress=100",
        "DELETE FROM goals",
    ],
)
def test_changed_goal_cannot_create_a_reminder(say, change):
    _save_step(say)
    assert say(_GOAL_COMMAND)[1]
    with ultron_safety.db() as con:
        con.execute(change)
    assert "changed" in say("yes")[0]
    assert "no upcoming" in say("list reminders")[0]


@pytest.mark.parametrize("number", ["one or two", "zero", "two", "one"])
def test_goal_reminder_needs_one_active_goal_with_step(say, number):
    assert say("add goal learn music")[1]
    say("yes")
    result, pending = say(_GOAL_COMMAND.replace("one", number))
    assert not pending and "goal" in result.lower()
    assert "learn music" not in result
    assert "no upcoming" in say("list reminders")[0]


def test_goal_reminder_checks_permissions_and_excludes_secrets(say, monkeypatch):
    from ultron.server import voice_modes

    _save_step(say)
    for denied in ("local_goals", "set_reminder"):
        monkeypatch.setattr(voice_modes, "allows", lambda session, name: name != denied)
        assert say(_GOAL_COMMAND) == (voice_modes.DENIED, False)
    monkeypatch.setattr(voice_modes, "allows", lambda *_: True)
    with ultron_safety.db() as con:
        con.execute("UPDATE goals SET next_step='password is secret12345'")
    reply, pending = say(_GOAL_COMMAND)
    assert not pending and "secret12345" not in reply


@pytest.mark.parametrize("denied", ["local_goals", "set_reminder"])
def test_goal_reminder_checks_permissions_again_at_confirmation(
    say, monkeypatch, denied
):
    from ultron.server import voice_modes

    _save_step(say)
    assert say(_GOAL_COMMAND)[1]
    monkeypatch.setattr(voice_modes, "allows", lambda session, name: name != denied)
    assert say("yes") == (voice_modes.DENIED, False)
    assert "no upcoming" in say("list reminders")[0]


def test_goal_reminder_cancellation_and_invalid_time(say):
    _save_step(say)
    reply, pending = say(_GOAL_COMMAND.replace("nine AM", "25:00"))
    assert not pending and "practice piano" not in reply
    assert say(_GOAL_COMMAND.replace("one", "number 1"))[1]
    assert "Reminder set" in say("yes")[0]
    assert "practice piano" in say("cancel reminder one")[0]
    assert "cancelled" in say("confirm")[0]
    reminder_schedule.collect_due(datetime.now() + timedelta(days=2))
    assert not reminder_schedule.take_notices()


@pytest.mark.parametrize("client", ["desktop", "hud&listening=1"])
def test_private_reminder_waits_for_active_desktop(say, monkeypatch, client):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import sentinel_mode, social_drafts

    monkeypatch.setattr(sentinel_mode, "look", lambda: "orb")
    monkeypatch.setattr(social_drafts, "take_reviews", lambda: [])
    monkeypatch.setattr(assistant_tools, "_HUD_LISTENING", {"at": 0})
    monkeypatch.setattr(assistant_tools, "_EVENTS", deque(maxlen=50))
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
    assert say("remind me in ten minutes to call the clinic")[1]
    say("yes")
    with ultron_safety.db() as con:
        due = con.execute("SELECT due FROM reminders").fetchone()[0]
    reminder_schedule.collect_due(datetime.fromtimestamp(due + 3600))
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    path = "/v1/ultron/events?client=" + client
    with TestClient(app, base_url="http://127.0.0.1") as api:
        assert not api.get(path).json()["events"]
        assert not reminder_schedule.take_notices()
        with ultron_safety.db() as con:
            assert con.execute("SELECT COUNT(*) FROM reminder_receipts").fetchone() == (
                0,
            )
            assert con.execute("SELECT ts FROM reminder_notices").fetchone() == (due,)
        monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
        (notice,) = api.get(path).json()["events"]
        assert "clinic" in notice["text"] and notice["ts"] == due
        assert not api.get(path).json()["events"]
        assert reminder_schedule.acknowledge(notice["receipt"])
        assert not api.get(path).json()["events"]


def test_missed_series_preserves_due_time_before_advancing(say):
    prompt, pending = say("remind me every day at 9 AM to call the clinic")
    assert pending
    say("yes")
    with ultron_safety.db() as con:
        due = con.execute("SELECT due FROM reminders").fetchone()[0]
    reminder_schedule.collect_due(datetime.fromtimestamp(due + 86400 * 3))
    with ultron_safety.db() as con:
        assert con.execute("SELECT ts FROM reminder_notices").fetchall() == [(due,)]
        assert con.execute("SELECT due FROM reminders").fetchone()[0] > due
    assert "recent input" in prompt and "ten minutes" in prompt


@pytest.fixture
def booked(say):
    assert say("Add event private workshop tomorrow at 10 am for 45 minutes")[1]
    assert "Added local appointment 1" in say("yes")[0]
    return say


def test_spoken_reschedule_preserves_identity_duration_and_privacy(booked):
    command = "Hey Kim, reschedule appointment number one to tomorrow at ten fifteen AM"
    prompt, pending = booked(command)
    assert pending and "private workshop" in prompt and "No invitations" in prompt
    assert "10:00 to 10:45" in prompt and "10:15 to 11:00" in prompt
    booked("cancel")
    assert "10:00 to 10:45" in booked("show calendar tomorrow")[0]
    assert booked(command)[1]
    answer, pending = booked("confirm")
    assert not pending and "Moved local appointment 1" in answer
    assert "No invitations sent" in answer
    agenda = booked("show calendar tomorrow")[0]
    assert "Appointment 1, private workshop" in agenda and "10:15 to 11:00" in agenda
    assert agenda.count("Appointment") == 1
    audit = str(ultron_safety.recent_actions())
    assert "private workshop" not in audit and "10:15" not in audit


def test_reschedule_rechecks_availability_inside_booking_transaction(booked):
    assert booked("move event 1 to tomorrow at 2 PM")[1]
    args = ultron_brain._DRAFTS["reminder-test"]["args"]
    with ultron_safety.db() as con:
        con.execute(
            "INSERT INTO appointments(title,start,finish) VALUES(?,?,?)",
            ("another private event", args["finish"] - 60, args["finish"] + 900),
        )
    answer, pending = booked("yes")
    assert not pending and "overlaps" in answer and "private" not in answer
    assert "10:00 to 10:45" in booked("list events tomorrow")[0]
    assert booked("move event 1 to tomorrow at 15:00")[1]
    assert "Moved local appointment 1" in booked("yes")[0]


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE appointments SET title='revised'",
        "UPDATE appointments SET start=start+60",
        "UPDATE appointments SET finish=finish+60",
        "DELETE FROM appointments",
    ],
)
def test_reschedule_rejects_stale_source(booked, change):
    assert booked("move appointment one to tomorrow at noon")[1]
    with ultron_safety.db() as con:
        con.execute(change)
        expected = con.execute("SELECT * FROM appointments").fetchall()
    assert "changed" in booked("yes")[0]
    with ultron_safety.db() as con:
        assert con.execute("SELECT * FROM appointments").fetchall() == expected


def test_reschedule_rechecks_mode_before_commit(booked, monkeypatch):
    from ultron.server import voice_modes

    monkeypatch.setattr(voice_modes, "_sessions", {})
    assert booked("reschedule appointment 1 to tomorrow at noon")[1]
    voice_modes.command("reminder-test", "companion mode")
    assert booked("yes")[0] == voice_modes.DENIED
    voice_modes.clear("reminder-test")
    assert "10:00 to 10:45" in booked("show calendar tomorrow")[0]


@pytest.mark.parametrize(
    "target",
    [
        "tomorrow at 10 AM",
        "tomorrow at eleven",
        "tomorrow at 23:30",
        "2020-02-31 at 10 AM",
        "tomorrow at noon and send invites",
    ],
)
def test_reschedule_ambiguous_or_invalid_target_stays_local(booked, target):
    assert not booked("reschedule appointment 1 to " + target)[1]
    assert "10:00 to 10:45" in booked("show calendar tomorrow")[0]


def test_reschedule_refuses_if_original_has_started(booked, monkeypatch):
    from types import SimpleNamespace

    from ultron.server import voice_calendar

    assert booked("move event 1 to tomorrow at noon")[1]
    original = ultron_brain._DRAFTS["reminder-test"]["args"]["move"]
    monkeypatch.setattr(
        voice_calendar, "time", SimpleNamespace(time=lambda: original[2])
    )
    assert "time changed" in booked("yes")[0]
    assert "10:00 to 10:45" in booked("show calendar tomorrow")[0]


def test_reschedule_detects_existing_conflict_and_allows_adjacent_slot(booked):
    assert booked("add appointment private lunch tomorrow at noon for 30 minutes")[1]
    assert "Added" in booked("confirm")[0]
    answer, pending = booked("move event one to tomorrow at 11:30 AM")
    assert not pending and "overlaps" in answer and "private lunch" not in answer
    assert booked("move event one to tomorrow at 11:15 AM")[1]
    assert "11:15 to 12:00" in booked("confirm")[0]


def test_reschedule_rechecks_local_display_time(booked, monkeypatch):
    from ultron.server import voice_calendar

    assert booked("move event one to tomorrow at noon")[1]
    old = ultron_brain._DRAFTS["reminder-test"]["args"]["move"]
    display = voice_calendar._when
    monkeypatch.setattr(
        voice_calendar,
        "_when",
        lambda a, b: "different local time" if a == old[2] else display(a, b),
    )
    assert "time changed" in booked("confirm")[0]
    with ultron_safety.db() as con:
        assert con.execute("SELECT * FROM appointments").fetchall() == [old]
