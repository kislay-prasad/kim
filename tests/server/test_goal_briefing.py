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
