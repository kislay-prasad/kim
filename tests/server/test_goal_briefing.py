"""Local voice commands use real SQLite with isolated state."""

import pytest

pytest.importorskip("fastapi")
from ultron.server import assistant_tools, ultron_brain, ultron_safety  # noqa: E402


@pytest.fixture
def say(tmp_path, monkeypatch):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "goals.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))

    def fail(*a, **kw):
        pytest.fail("Unexpected provider or outbound call")

    for method in ("_local", "_chat_stream", "_prefetch"):
        monkeypatch.setattr(ultron_brain, method, fail)
    monkeypatch.setattr(assistant_tools.httpx, "post", fail)

    def send(text, session="goals"):
        return ultron_brain.reply(
            session, [{"role": "user", "content": text}], local_only=False
        )

    return send


def test_brief_tracks_goals_and_reminders(say):
    assert say("Hey Kim, add a goal to learn Spanish")[1]
    assert "No goals" in say("List my goals", "other")[0]
    assert "Added goal 1" in say("yes")[0]
    for field, value in [
        ("progress", "40 percent"),
        ("milestone", "Spanish exam"),
        ("next step", "read a novel"),
    ]:
        assert say(f"set goal 1 {field} to {value}")[1]
        assert "updated" in say("yes")[0]
    listed = say("list goals")[0]
    assert "Spanish exam" in listed and "40 percent" in listed
    assert say("remind me in five minutes to water plants")[1]
    say("yes")
    brief = say("Give me my morning briefing.")[0]
    for detail in ("learn Spanish", "read a novel", "water plants"):
        assert detail in brief
        assert detail not in str(ultron_safety.recent_actions())
    assert say("complete goal 1")[1]
    say("yes")
    assert "learn Spanish" not in say("morning brief")[0]
    assert "100 percent" in say("list my goals")[0]


def test_cancel_and_stale_changes(say):
    say("create a goal to finish exams")
    say("cancel")
    assert "No goals" in say("show goals")[0]
    say("add goal study")
    say("yes")
    assert not say("set goal 1 progress to 101 percent")[1]
    assert say("delete goal 1")[1]
    assert say("update goal 1 title to study harder", "other")[1]
    say("yes", "other")
    assert "changed" in say("yes")[0]
    assert "study harder" in say("delete goal 1")[0]
    assert "deleted" in say("confirm")[0]
    assert "No goals" in say("list goals")[0]


def test_suggestions_use_visible_approved_preferences_and_respect_edits(say):
    def approve(command):
        assert say(command)[1]
        say("yes")

    approve("add a goal to learn drawing")
    approve("set goal 1 next step to sketch a tree")
    approve("add a goal to learn Spanish")
    approve("set goal 2 next step to read a novel")
    assert say("remember that I prefer working on Spanish")[1]
    say("cancel")
    assert "sketch a tree" in say("what should I work on next?")[0]
    approve("remember that I prefer working on Spanish")
    approve("remember that I prefer 25 minute focus sessions")
    suggestion, pending = say("Hey Kim, what should I focus on?")
    assert not pending
    assert "read a novel" in suggestion and "25 minutes" in suggestion
    assert "memory 1" in suggestion and "memory 2" in suggestion
    assert "Spanish" not in str(ultron_safety.recent_actions())
    approve("edit memory 1 to I prefer working on drawing")
    assert "sketch a tree" in say("suggest a next task")[0]
    approve("delete memory 2")
    assert "25 minutes" not in say("what should I work on?")[0]
    approve("complete goal 1")
    answer = say("suggest my next task")[0]
    assert "read a novel" in answer and "No active goal matched" in answer
    approve("delete memory 1")
    assert "No focus preferences" in say("what should I work on?")[0]


def test_no_automatic_actions_or_persistent_profile(say):
    assert "No active goals" in say("what should I work on?")[0]
    for command in (
        "add goal paint",
        "remember that I prefer 999 minute focus sessions",
    ):
        assert say(command)[1]
        say("yes")
    assert "999" not in say("what should I work on?")[0]
    with ultron_safety.db() as con:
        assert con.execute("SELECT COUNT(*) FROM memory").fetchone() == (1,)
        assert con.execute("SELECT COUNT(*) FROM reminders").fetchone() == (0,)
    say("switch to developer mode", "locked")
    assert "unavailable" in say("what should I focus on?", "locked")[0]
    say("standard mode", "locked")


def test_daily_notice_approval_and_conflict(say, monkeypatch):
    monkeypatch.setenv("ULTRON_BRIEF_TIME", "08:15")
    query = "What time is my morning briefing?"
    prompt, pending = say("Hey Kim, set my morning briefing to 7:30 a.m.")
    assert pending and "07:30" in prompt and "notice" in prompt
    assert "08:15" in say(query, "reader")[0]
    say("cancel")
    assert "08:15" in say(query)[0]
    assert say("schedule morning brief at 9 AM")[1]
    assert say("set morning briefing to 10:05", "other")[1]
    assert "10:05" in say("yes", "other")[0]
    assert "changed" in say("yes")[0]
    assert "10:05" in say(query)[0]
    assert "10:05" not in str(ultron_safety.recent_actions())
    assert say("turn off my morning brief")[1]
    assert "off" in say("yes")[0]
    assert "off" in say(query)[0]
    assert "No active goals" in say("read my morning briefing")[0]


@pytest.mark.parametrize("value", ["12:30", "7 pm", "25:60", "7:05 and delete files"])
def test_daily_notice_rejects_invalid_requests_locally(say, value):
    answer, pending = say("set morning brief to " + value)
    assert not pending and "morning" in answer
    with ultron_safety.db() as con:
        assert not con.execute("SELECT * FROM kv WHERE k LIKE 'brief_%'").fetchall()


def test_morning_notice_is_generic_once_per_day_and_can_be_withdrawn(say, monkeypatch):
    from collections import deque
    from datetime import datetime

    from ultron.server import app_tracker, social_drafts

    class Clock(datetime):
        @classmethod
        def now(cls):
            return morning

    monkeypatch.setattr(assistant_tools, "datetime", Clock)
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)

    monkeypatch.setattr(assistant_tools, "_EVENTS", deque(maxlen=50))
    monkeypatch.setattr(social_drafts, "take_reviews", lambda: [])
    monkeypatch.setenv("ULTRON_BRIEF_TIME", "")
    morning = datetime(2099, 5, 1, 7, 30)
    assistant_tools._queue_brief(morning)
    assert not assistant_tools.pop_events()
    assert say("add goal private journal")[1]
    say("yes")
    assert say("set my morning brief to 7:30 AM")[1]
    say("confirm")
    assistant_tools._queue_brief(morning.replace(minute=29))
    assert not assistant_tools.pop_events()
    for _ in range(2):
        assistant_tools._queue_brief(morning)
    (notice,) = assistant_tools.pop_events()
    assert notice["kind"] == "brief" and "private" not in str(notice)
    assistant_tools._queue_brief(morning.replace(hour=11))
    assert not assistant_tools.pop_events()
    assistant_tools._queue_brief(morning.replace(day=2, hour=12))
    assert not assistant_tools.pop_events()
    assistant_tools._queue_brief(morning.replace(day=3))
    assert assistant_tools._EVENTS
    assistant_tools.push_event("other", "unrelated")
    assert say("disable morning briefing")[1]
    say("yes")
    assistant_tools._queue_brief(morning.replace(day=4))
    assert [e["kind"] for e in assistant_tools.pop_events()] == ["other"]


def test_notice_approval_rechecks_mode_and_expiry(say, monkeypatch):
    from ultron.server import voice_modes

    monkeypatch.setenv("ULTRON_BRIEF_TIME", "")
    command = "set morning briefing to seven thirty AM"
    answer, pending = say(command)
    assert pending and "07:30" in answer
    ultron_brain._DRAFTS["goals"]["expires"] = 0
    assert "expired" in say("yes")[0]
    assert say(command)[1]
    try:
        voice_modes.command("goals", "developer mode")
        assert say("yes")[0] == voice_modes.DENIED
        assert say(command)[0] == voice_modes.DENIED
    finally:
        voice_modes.clear("goals")
    assert "off" in say("what time is my morning brief")[0]


def test_setting_a_past_time_starts_tomorrow(say, monkeypatch):
    from collections import deque
    from datetime import datetime

    class Clock(datetime):
        @classmethod
        def now(cls):
            return cls(2028, 6, 3, 10, 15)

    monkeypatch.setattr(assistant_tools, "datetime", Clock)
    monkeypatch.setattr(assistant_tools, "_EVENTS", deque(maxlen=50))
    assert say("set my morning brief to nine fifteen")[1]
    assert "tomorrow" in say("yes")[0]
    assistant_tools._queue_brief(Clock.now())
    assert not assistant_tools._EVENTS
    assistant_tools._queue_brief(Clock.now().replace(day=4))
    assert len(assistant_tools._EVENTS) == 1


def test_spoken_goal_update_never_becomes_a_new_goal(say):
    assert say("create a goal to learn piano")[1]
    say("yes")
    prompt, pending = say("Hey Kim, set goal one progress to fifty percent.")
    assert pending and "Set progress for goal 1, learn piano, to 50" in prompt
    say("cancel")
    assert "0 percent" in say("show goals")[0]
    for request in (
        "set my goal number one progress to forty-five percent",
        "update goal one milestone to first recital",
        "goal one next step to learn one song",
    ):
        assert say(request)[1]
        assert "updated" in say("yes")[0]
    listing = say("list goals")[0]
    assert "45 percent" in listing and "first recital" in listing
    assert "learn one song" in say("morning briefing")[0]
    assert "Goal 2" not in listing
    assert say("complete goal one")[1]
    assert "updated" in say("yes")[0]
    assert "learn piano" not in say("morning briefing")[0]
    assert say("delete goal one")[1]
    assert "deleted" in say("yes")[0]
    assert "learn piano" not in str(ultron_safety.recent_actions())


@pytest.mark.parametrize(
    "command",
    [
        "set goal two progress to fifty percent",
        "set goal one progress to one hundred and one percent",
        "set goal one progress to fifty percent then delete goal one",
        "set goal one progress",
        "set goal one next step to",
        "set goal -1 progress to fifty percent",
        "set goal won progress to fifty percent",
        "set goal number one next step",
        "set my goal 1 progress to minus ten",
        "set goal one hundred and three title to walk",
        "set goal one and two title to walk",
    ],
)
def test_invalid_spoken_updates_cannot_propose_creation(say, command):
    say("add goal walk")
    say("yes")
    answer, pending = say(command)
    assert not pending and "Add the goal" not in answer
    assert "goals" not in ultron_brain._DRAFTS


def test_compound_spoken_goal_number_and_stale_approval(say):
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO goals(title) VALUES(?)", [(f"task {i}",) for i in range(1, 24)]
        )
    assert "task 6" in say("list my goals page two")[0]
    assert say("set goal twenty three progress to one hundred percent")[1]
    assert say("set goal 23 progress to seventy five percent", "other")[1]
    assert "updated" in say("yes", "other")[0]
    assert "changed" in say("yes")[0]
    assert "task 23, 75 percent" in say("list goals page five")[0]
    assert say("set goal to read one book")[1]
    assert "Added goal 24" in say("yes")[0]


def test_brief_prioritizes_current_and_upcoming_local_appointments(say, monkeypatch):
    from datetime import datetime, timedelta

    from ultron.server import goal_briefing

    class Clock(datetime):
        @classmethod
        def now(cls):
            return cls(2030, 6, 4, 10, 0)

    monkeypatch.setattr(goal_briefing, "datetime", Clock)
    now = Clock.now()
    with ultron_safety.db() as con:
        for name, begin, end in [
            ("finished early", -180, -120),
            ("finished later", -120, -90),
            ("just ended", -90, -30),
            ("in session", -30, 10),
            ("next meeting", 15, 30),
            ("follow up", 30, 45),
            ("late review", 60, 90),
            ("tomorrow meeting", 840, 860),
        ]:
            con.execute(
                "INSERT INTO appointments(title,start,finish) VALUES(?,?,?)",
                (
                    name,
                    (now + timedelta(minutes=begin)).timestamp(),
                    (now + timedelta(minutes=end)).timestamp(),
                ),
            )
    answer, pending = say("Hey Kim, give me my morning briefing.")
    assert not pending and "In progress" in answer
    assert (
        answer.index("in session")
        < answer.index("next meeting")
        < answer.index("follow up")
    )
    assert "more" in answer and "show calendar today" in answer.lower()
    for title in ("finished", "just ended", "late review", "tomorrow meeting"):
        assert title not in answer
    full = say("show calendar 2030-06-04")[0]
    assert "finished early" in full and "late review" in full
    assert "tomorrow meeting" not in full
    assert "in session" not in str(ultron_safety.recent_actions())


def test_brief_intervals_are_half_open_at_the_current_time(say, monkeypatch):
    from datetime import datetime

    from ultron.server import goal_briefing

    class Clock(datetime):
        @classmethod
        def now(cls):
            return cls(2030, 6, 4, 9)

    monkeypatch.setattr(goal_briefing, "datetime", Clock)
    now = Clock.now().timestamp()
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO appointments(title,start,finish) VALUES(?,?,?)",
            [("already done", now - 600, now), ("starting now", now, now + 600)],
        )
    answer = say("read my morning brief")[0]
    assert "already done" not in answer
    assert "starting now" in answer and "In progress" in answer
    assert "show calendar today" not in answer.lower()


@pytest.mark.parametrize(
    ("spoken", "time"),
    [
        ("seven oh five", "07:05"),
        ("eight twenty-seven AM", "08:27"),
        ("eleven fifty nine a.m.", "11:59"),
        ("twelve fifteen AM", "00:15"),
        ("midnight", "00:00"),
        ("9:13", "09:13"),
    ],
)
def test_spoken_morning_minutes_need_approval(say, monkeypatch, spoken, time):
    monkeypatch.setenv("ULTRON_BRIEF_TIME", "")
    request = "Hey Kim, schedule my morning briefing for " + spoken
    prompt, pending = say(request)
    assert pending and time in prompt and "only announce" in prompt
    say("cancel")
    assert "off" in say("what time is my morning briefing")[0]
    assert say(request)[1]
    assert time in say("yes")[0]
    assert time in say("what time is my morning briefing")[0]
    assert time not in str(ultron_safety.recent_actions())


@pytest.mark.parametrize(
    "value",
    [
        "noon",
        "twelve thirty",
        "12:15 pm",
        "seven PM",
        "seven oh ten",
        "seven sixty",
        "eight or nine",
        "nine AM and send email",
        "7:30 PM AM",
    ],
)
def test_invalid_spoken_morning_times_never_create_a_draft(say, value):
    result, pending = say("set my morning brief for " + value)
    assert not pending and "morning time" in result
    assert not ultron_brain._DRAFTS
    with ultron_safety.db() as con:
        assert not con.execute("SELECT * FROM kv WHERE k LIKE 'brief_%'").fetchall()


def test_focus_duration_uses_approved_spoken_memory(say):
    assert say("add a goal to practice piano")[1]
    say("yes")
    request = "remember that I prefer twenty five minute focus sessions"
    assert say(request)[1]
    say("cancel")
    assert "25 minutes" not in say("what should I focus on")[0]
    assert say(request)[1]
    say("yes")
    suggestion = say("what should I focus on")[0]
    assert "25 minutes" in suggestion and "memory 1" in suggestion
    assert say("edit memory 1 to I prefer forty-five-minute focus sessions")[1]
    say("yes")
    assert "45 minutes" in say("suggest my next task")[0]
    assert say("delete memory 1")[1]
    say("yes")
    assert "45 minutes" not in say("suggest my next task")[0]


def test_brief_continues_by_goal_id_across_changes_and_sessions(say):
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO goals(title, progress, next_step) VALUES (?, ?, ?)",
            [
                (f"Topic {i}", 100 if i in (2, 5) else 10, f"Practice {i}")
                for i in range(1, 10)
            ],
        )
    brief, pending = say("Hey Kim, read my morning briefing.")
    assert not pending
    assert "Practice 4" in brief and "Topic 6" not in brief
    assert "read active goals after goal 4" in brief
    assert "Topic 2" not in brief
    assert say("complete goal one")[1]
    say("yes")
    assert say("delete goal four")[1]
    say("yes")
    more, pending = say("Read my active goals after goal four.", "new")
    assert not pending
    assert "Today is" not in more and "Topic 5" not in more
    assert all(f"Practice {i}" in more for i in (6, 7, 8))
    assert "Topic 9" not in more and "read active goals after goal 8" in more
    last = say("list active goals after goal 8")[0]
    assert "Practice 9" in last and "after goal" not in last
    assert "No more active goals" in say("read active goals after goal nine")[0]
    assert "Practice 6" not in str(ultron_safety.recent_actions())


def test_brief_exact_limit_and_active_list_exclude_completed(say):
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO goals(title, progress) VALUES (?, ?)",
            [("finished", 100), ("first", 0), ("second", 5), ("third", 70)],
        )
    for command in ("morning brief", "list my active goals"):
        answer, pending = say(command)
        assert not pending and "third" in answer
        assert "finished" not in answer and "after goal" not in answer
    assert "finished" in say("list goals")[0]


@pytest.mark.parametrize("suffix", ["zero", "-1", "one or two", "9" * 13, ""])
def test_invalid_goal_continuation_is_local_and_reveals_no_details(say, suffix):
    with ultron_safety.db() as con:
        con.execute("INSERT INTO goals(title) VALUES ('private topic')")
    answer, pending = say(f"read active goals after goal {suffix}".strip())
    assert not pending and "positive goal number" in answer
    assert "private topic" not in answer


def test_brief_pages_project_updates_across_changes(say):
    def approve(command):
        assert say(command)[1]
        assert not say("yes")[1]

    for name in ("Atlas", "Birch", "Cedar", "Delta", "Evergreen", "Fir"):
        approve(f"create project {name}")
    approve("set project one task to prepare charts")
    approve("set project two deadline to 2027-07-19")
    approve("set project three task to book venue")
    approve("set project three decision to private notes")
    approve("set project four deadline to 2027-08-21")
    approve("set project four task to order paper")
    approve("set project five objective to private objective")

    brief, pending = say("Hey Kim, read my morning briefing.")
    assert not pending
    assert "order paper" in brief and "2027-08-21" in brief
    assert "book venue" in brief and "private" not in brief
    assert "Birch" not in brief and "Atlas" not in brief
    assert "read project updates before project 3" in brief

    approve("delete project three")
    approve("set project six task to new work")
    approve("set project one task to prepare maps")
    more, pending = say("read my project updates before project three", "other")
    assert not pending
    assert "Birch" in more and "2027-07-19" in more
    assert "prepare maps" in more and "prepare charts" not in more
    assert "new work" not in more and "Delta" not in more
    assert "before project" not in more
    assert "prepare maps" not in str(ultron_safety.recent_actions())


def test_project_updates_exact_limit_and_empty_page(say):
    assert "No project updates" in say("list project updates")[0]
    for number in (1, 2):
        assert say(f"create project Topic {number}")[1]
        say("yes")
        assert say(f"set project {number} task to write draft")[1]
        say("yes")
    for command in ("morning brief", "show project updates"):
        answer, pending = say(command)
        assert not pending and answer.count("write draft") == 2
        assert "before project" not in answer
    assert "No more project updates" in say("read project updates before project 1")[0]


@pytest.mark.parametrize(
    "suffix", ["zero", "-2", "9999999999999", "one and delete project two"]
)
def test_invalid_project_update_boundary_stays_local(say, suffix):
    answer, pending = say("read project updates before project " + suffix)
    assert not pending and "Try read project updates" in answer


def test_project_updates_require_project_permission(say, monkeypatch):
    from ultron.server import voice_modes

    monkeypatch.setattr(
        voice_modes, "allows", lambda conv, name: name != "local_projects"
    )
    for command in ("morning brief", "read project updates before project two"):
        assert say(command)[0] == voice_modes.DENIED


def test_no_implicit_morning_notice(say, monkeypatch):
    monkeypatch.delenv("ULTRON_BRIEF_TIME", raising=False)
    assert "off" in say("what time is my morning brief")[0]
    prompt, pending = say("set morning brief to seven AM")
    assert pending and "recent input" in prompt and "noon" in prompt
    say("cancel")
    assert "off" in say("what time is my morning brief")[0]


@pytest.fixture
def morning(say, monkeypatch):
    from collections import deque
    from datetime import datetime

    from ultron.server import app_tracker, social_drafts

    class Clock(datetime):
        current = datetime(2028, 6, 3, 9, 0)

        @classmethod
        def now(cls):
            return cls.current

    monkeypatch.setenv("ULTRON_BRIEF_TIME", "08:00")
    monkeypatch.setattr(assistant_tools, "datetime", Clock)
    monkeypatch.setattr(assistant_tools, "_EVENTS", deque(maxlen=50))
    monkeypatch.setattr(social_drafts, "take_reviews", lambda: [])
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
    assistant_tools._queue_brief(Clock.now())
    return Clock


def test_brief_waits_without_blocking_other_events_and_survives_restart(
    morning, monkeypatch
):
    from ultron.server import app_tracker

    assistant_tools.push_event("other", "unrelated")
    assert [e["kind"] for e in assistant_tools.pop_events()] == ["other"]
    assert not assistant_tools.pop_events()
    assistant_tools._EVENTS.clear()
    assistant_tools._queue_brief(morning.now())
    assert len(assistant_tools._EVENTS) == 1
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
    (notice,) = assistant_tools.pop_events()
    assert notice["kind"] == "brief"
    assistant_tools._queue_brief(morning.now())
    assert not assistant_tools.pop_events()


@pytest.mark.parametrize("change", [{"hour": 12}, {"day": 4}, {"hour": 7}])
def test_deferred_brief_expires_or_rechecks_clock(morning, monkeypatch, change):
    from ultron.server import app_tracker

    morning.current = morning.now().replace(**change)
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
    assert not assistant_tools.pop_events()
    assert not assistant_tools._EVENTS


def test_schedule_change_withdraws_deferred_notice(morning, say, monkeypatch):
    from ultron.server import app_tracker

    assert not assistant_tools.pop_events()
    assert say("disable morning brief")[1]
    say("yes")
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
    assistant_tools._queue_brief(morning.now())
    assert not assistant_tools.pop_events()


def test_lock_during_brief_claim_defers_until_next_scheduler_tick(morning, monkeypatch):
    from ultron.server import app_tracker

    checks = iter([True, False])
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: next(checks))
    assert not assistant_tools.pop_events()
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
    assistant_tools._queue_brief(morning.now())
    (notice,) = assistant_tools.pop_events()
    assert notice["kind"] == "brief"
