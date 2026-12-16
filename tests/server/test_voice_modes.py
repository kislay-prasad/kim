"""Exercise mode changes through the same transcript path as the HUD."""

from unittest.mock import Mock

import pytest

pytest.importorskip("fastapi")
from ultron.server import ultron_brain as brain  # noqa: E402
from ultron.server import voice_gemini, voice_modes  # noqa: E402


@pytest.fixture
def say(monkeypatch, tmp_path):
    monkeypatch.setattr(voice_modes, "_sessions", {})
    monkeypatch.setattr(brain, "_DRAFTS", {})
    monkeypatch.setattr("ultron.server.ultron_safety.DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(brain, "LOCAL_URL", "http://127.0.0.1:11434")

    def reply(text, session="a", local=True):
        return brain.reply(
            session, [{"role": "user", "content": text}], local_only=local
        )

    return reply


@pytest.mark.parametrize("name", voice_modes.MODES)
def test_session_style(say, monkeypatch, name):
    local = Mock(return_value={"content": "Hi"})
    monkeypatch.setattr(brain, "_local", local)
    assert (
        voice_modes.MODES[name].suggestion in say(f"Hey Kim, switch to {name} mode.")[0]
    )
    assert "Standard" in say("Which mode is active?", "b")[0]
    assert name.title() in say("What mode am I in?")[0]
    say("Tell me a story")
    assert voice_modes.MODES[name].tone in local.call_args.args[0][0]["content"]
    assert "Standard" in say("standard mode")[0]


def test_restriction_applies_to_model_and_shortcuts(say, monkeypatch):
    say("casual companion mode")
    raw = Mock(side_effect=AssertionError("forbidden"))
    monkeypatch.setattr(brain, "_run_tool_raw", raw)

    def chat(messages, tools):
        assert not tools
        if messages[-1]["role"] == "tool":
            assert messages[-1]["content"] == voice_modes.DENIED
            yield "Unavailable."
            return {"content": "Unavailable."}
        return {
            "tool_calls": [
                {"id": "fake", "function": {"name": "system_status", "arguments": "{}"}}
            ]
        }

    monkeypatch.setattr(voice_gemini, "stream", chat)
    assert say("check my laptop health")[0] == voice_modes.DENIED
    assert say("forget my voice")[0] == voice_modes.DENIED
    assert say("tell me something", local=False)[0] == "Unavailable."
    raw.assert_not_called()


def test_secretary_still_asks_and_switch_discards_draft(say):
    say("secretary mode")
    assert say("remind me in ten minutes to stretch")[1]
    assert not say("switch to developer mode")[1]
    assert say("list reminders")[0] == voice_modes.DENIED
    say("secretary mode")
    assert "no upcoming" in say("list reminders")[0]
    assert say("remind me in ten minutes to stretch")[1]
    assert "Reminder set" in say("yes")[0]


def test_non_windows_still_loads_local_tools(monkeypatch):
    monkeypatch.setattr(brain, "_WINDOWS", False)
    names = {tool["function"]["name"] for tool in brain._tools()}
    assert "desktop_click" not in names
    assert "set_reminder" in names
