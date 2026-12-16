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
