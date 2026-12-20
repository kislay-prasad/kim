"""Read later reminders through the local speech route using a real SQLite store."""

from datetime import datetime, timedelta

import pytest

pytest.importorskip("fastapi")
from ultron.server import (  # noqa: E402
    assistant_tools,
    ultron_brain,
    ultron_safety,
    voice_modes,
)


@pytest.fixture
def say(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "agenda.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(voice_modes, "_sessions", {})

    def offline(*args, **kwargs):
        pytest.fail("Reminder listing must stay local")

    for method in ("_local", "_chat_stream", "_prefetch"):
        monkeypatch.setattr(ultron_brain, method, offline)
    now = datetime.now() + timedelta(days=1)
    with ultron_safety.db() as con:
        # ID 8 is earliest, IDs 1–6 tie, ID 7 is last.
        con.executemany(
            "INSERT INTO reminders(due,text) VALUES (?,?)",
            [
                ((now + timedelta(hours=h)).timestamp(), f"private task {i}")
                for i, h in enumerate([1, 1, 1, 1, 1, 1, 2, 0], 1)
            ],
        )
        con.execute("INSERT INTO reminder_schedule VALUES (6,'weekday',9,0)")

    def send(text):
        return ultron_brain.reply(
            "agenda", [{"role": "user", "content": text}], local_only=False
        )

    return send


def test_reminder_continuation_orders_ties_and_preserves_cancel_review(say):
    first, pending = say("Hey Kim, list my upcoming reminders.")
    assert not pending and first.index("task 8") < first.index("task 1")
    assert "task 4" in first and "task 5" not in first
    assert "list reminders after reminder 4" in first
    with ultron_safety.db() as con:
        con.execute("UPDATE reminders SET done=1 WHERE id=1")
    rest, pending = say("Read my reminders after reminder four")
    assert not pending and "task 4" not in rest
    assert rest.index("task 5") < rest.index("task 6") < rest.index("task 7")
    assert "every weekday" in rest and "after reminder" not in rest
    assert "no more" in say("list reminders after reminder 7")[0].lower()
    prompt, pending = say("cancel reminder six")
    assert pending and "all future" in prompt and "task 6" in prompt
    say("cancel")
    assert "task 6" in say("show reminders after reminder 4")[0]
    assert "private task" not in str(ultron_safety.recent_actions())


def test_cancelled_anchor_requires_fresh_list(say):
    assert say("cancel reminder 4")[1]
    assert "cancelled" in say("yes")[0]
    answer, pending = say("list reminders after reminder four")
    assert not pending and "list reminders" in answer.lower()
    assert "private task" not in answer


def test_brief_offers_next_reminders_only_when_needed(say):
    brief = say("morning brief")[0]
    assert "task 2" in brief and "task 3" not in brief
    assert "list reminders after reminder 2" in brief
    more = say("list reminders after reminder two")[0]
    assert "task 3" in more and "task 7" in more and "after reminder" not in more
    with ultron_safety.db() as con:
        con.execute("UPDATE reminders SET done=1 WHERE id BETWEEN 3 AND 7")
    assert "after reminder" not in say("morning brief")[0]


@pytest.mark.parametrize("number", ["zero", "-2", "two or three", "9" * 13, ""])
def test_bad_reminder_anchor_never_discloses_the_first_page(say, number):
    answer, pending = say(f"list reminders after reminder {number}".strip())
    assert not pending and "number" in answer
    assert "private task" not in answer


def test_mode_blocks_later_reminders(say):
    say("developer mode")
    assert say("list reminders after reminder 4") == (voice_modes.DENIED, False)
