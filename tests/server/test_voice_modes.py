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
    local = Mock(return_value=iter(["Hi"]))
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


@pytest.mark.parametrize(
    "name",
    [
        "recall",
        "list_reminders",
        "morning_brief",
        "system_status",
        "startup_apps",
        "read_clipboard",
        "local_connectivity",
        "local_files",
        "unknown_tool",
    ],
)
@pytest.mark.parametrize("structured", [True, False])
def test_model_cannot_invoke_private_or_undeclared_tools(
    say, monkeypatch, name, structured
):
    raw = Mock(return_value="private-data")
    monkeypatch.setattr(brain, "_run_tool_raw", raw)
    monkeypatch.setattr(brain, "_prefetch", lambda *_: None)

    def chat(messages, tools):
        if messages[-1]["role"] == "tool":
            assert "private-data" not in str(messages)
            assert "unavailable" in messages[-1]["content"]
            yield "Unavailable."
            return {"content": "Unavailable."}
        if not structured:
            return {"content": f"<function={name}></function>"}
        return {
            "tool_calls": [
                {"id": "fake", "function": {"name": name, "arguments": "{}"}}
            ]
        }

    monkeypatch.setattr(voice_gemini, "stream", chat)
    assert say("please help", local=False) == ("Unavailable.", False)
    raw.assert_not_called()


def test_gemini_declarations_exclude_private_reads(say, monkeypatch):
    def chat(messages, tools):
        offered = {tool["function"]["name"] for tool in tools}
        assert "set_reminder" in offered
        assert not offered.intersection(
            {
                "recall",
                "list_reminders",
                "system_status",
                "startup_apps",
                "morning_brief",
            }
        )
        yield "Ready."
        return {"content": "Ready."}

    monkeypatch.setattr(voice_gemini, "stream", chat)
    assert say("please help", local=False) == ("Ready.", False)


def test_cloud_selection_keeps_direct_personal_reads_local(say, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("Private request reached the model")

    monkeypatch.setattr(voice_gemini, "stream", fail)
    assert say("Remember that I like tea", local=False)[1]
    assert "Remembered" in say("yes", local=False)[0]
    assert "like tea" in say("what do you remember?", local=False)[0]
    assert "no upcoming" in say("list reminders", local=False)[0]


def test_startup_entries_are_local_and_require_fresh_consent(say, monkeypatch):
    from ultron.server import pc_control, ultron_safety

    entries = Mock(
        return_value=[
            {"name": "PrivateApp", "enabled": True},
            {"name": "<unsafe>", "enabled": False},
        ]
    )
    monkeypatch.setattr(pc_control, "_startup_entries", entries)
    monkeypatch.setattr(voice_gemini, "stream", lambda *_: pytest.fail("cloud"))
    assert say("List my startup apps", local=False)[1]
    say("cancel")
    entries.assert_not_called()
    assert say("Show startup apps", local=False)[1]
    answer, pending = say("yes", local=False)
    assert not pending
    assert "PrivateApp, enabled" in answer and "Hidden name, disabled" in answer
    assert "PrivateApp" not in str(ultron_safety.recent_actions())
    entries.assert_called_once_with()


def test_model_may_request_approved_reminder_but_cannot_skip_preview(say, monkeypatch):
    monkeypatch.setattr(brain, "_prefetch", lambda *_: None)

    def chat(messages, tools):
        assert any(t["function"]["name"] == "set_reminder" for t in tools)
        return {
            "tool_calls": [
                {
                    "id": "preview",
                    "function": {
                        "name": "set_reminder",
                        "arguments": '{"text":"stretch","in_minutes":10}',
                    },
                }
            ]
        }
        yield

    monkeypatch.setattr(voice_gemini, "stream", chat)
    answer, pending = say("Please help schedule a reminder for stretching", local=False)
    assert pending and "stretch" in answer
    assert not say("cancel")[1]
    assert "no upcoming" in say("list reminders")[0]


@pytest.mark.parametrize(
    "request_text, action",
    [
        ("Read my clipboard", "read_clipboard"),
        ("Forget my voice", "reset_voice"),
    ],
)
def test_private_approval_rechecks_current_mode(say, monkeypatch, request_text, action):
    from ultron import voice_id
    from ultron.server import assistant_tools, ultron_safety, voice_clipboard

    monkeypatch.setattr(voice_clipboard, "_sequence", lambda: 42)
    monkeypatch.setattr(voice_id, "revision", lambda: "test-revision")
    execute = Mock(return_value="unexpected")
    monkeypatch.setattr(assistant_tools, "execute", execute)
    assert say(request_text)[1]
    assert brain._DRAFTS["a"]["action"] == action
    voice_modes.command("a", "companion mode")
    assert say("confirm") == (voice_modes.DENIED, False)
    execute.assert_not_called()
    assert "a" not in brain._DRAFTS
    assert not any(
        row["tool"].startswith("approved:") for row in ultron_safety.recent_actions()
    )


@pytest.mark.parametrize(
    "tool, action, allowed",
    [
        ("future_tool", "future_action", False),
        ("future_tool", "remember", False),
        ("remember", "future_action", False),
        ("remember", "remember", True),
    ],
)
def test_approval_requires_both_tool_and_action_in_current_mode(
    say, monkeypatch, tool, action, allowed
):
    from types import SimpleNamespace

    module = SimpleNamespace(
        __name__="test_tool",
        NAMES={tool},
        run=Mock(return_value={"confirm": "Continue?", "action": action, "args": {}}),
        execute=Mock(return_value="Completed"),
    )
    monkeypatch.setattr(brain, "_modules", lambda: (module,))
    brain._run_tool("a", tool, {})
    assert "a" in brain._DRAFTS
    voice_modes.command("a", "secretary mode")
    result, pending = say("yes")
    assert not pending
    if allowed:
        assert result == "Completed"
        module.execute.assert_called_once_with(action, {})
    else:
        assert result == voice_modes.DENIED
        module.execute.assert_not_called()


@pytest.mark.parametrize("change", ["missing", "withdrawn"])
def test_approval_requires_registered_preview_tool(say, monkeypatch, change):
    from ultron.server import assistant_tools

    execute = Mock(return_value="unexpected")
    monkeypatch.setattr(assistant_tools, "execute", execute)
    assert say("Remember that I like tea")[1]
    if change == "missing":
        brain._DRAFTS["a"].pop("tool")
    else:
        monkeypatch.setattr(assistant_tools, "NAMES", set())
    assert say("yes") == (voice_modes.DENIED, False)
    execute.assert_not_called()
