"""Voice sessions must keep approvals separate, short lived and single use."""

from unittest.mock import MagicMock

import pytest

pytest.importorskip("fastapi")

from ultron import ultron_desktop as desktop  # noqa: E402
from ultron.server import ultron_brain as brain  # noqa: E402


def test_desktop_wake_and_reset():
    assert (
        desktop._WAKE_PREFIX.sub("", "Hey Kim, what time is it?") == "what time is it?"
    )
    assert desktop._WAKE_PREFIX.match("Kim!")
    assert not desktop._WAKE_PREFIX.match("Kimberly")
    assert not desktop._WAKE_PREFIX.match("Tell Kim yes")
    first = desktop.Brain(MagicMock())
    second = desktop.Brain(MagicMock())
    old = first.conversation_id
    assert old != second.conversation_id
    first.reset_session()
    assert first.conversation_id != old


def test_defaults_are_unique():
    assert (
        brain._ReplyRequest(messages=[]).conversation_id
        != brain._ReplyRequest(messages=[]).conversation_id
    )


@pytest.mark.parametrize("expired", [False, True])
def test_approval_requires_same_session_and_unexpired_action(monkeypatch, expired):
    tool = MagicMock()
    tool.__name__ = "fixture"
    tool.NAMES = {"fixture"}
    tool.run.return_value = {"confirm": "Approve?", "action": "test", "args": {}}
    tool.execute.return_value = "done"
    monkeypatch.setattr(brain, "_modules", lambda: (tool,))
    monkeypatch.setattr(brain, "_instant", lambda *_: "no pending request")
    monkeypatch.setattr(brain, "log_action", MagicMock())
    monkeypatch.setattr(brain, "_DRAFTS", {})
    brain._run_tool_raw("first", "fixture", {})
    yes = [{"role": "user", "content": "yes"}]
    assert brain.reply("other", yes) == ("no pending request", False)
    tool.execute.assert_not_called()
    if expired:
        brain._DRAFTS["first"]["expires"] = 0
        assert "expired" in brain.reply("first", yes)[0]
    else:
        assert brain.reply("first", yes) == ("done", False)
    assert brain.reply("first", yes) == ("no pending request", False)
    assert tool.execute.call_count == (0 if expired else 1)
