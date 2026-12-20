"""Cancellation is cooperative and applies to a single voice session."""

from unittest.mock import Mock

import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import ultron_brain as brain  # noqa: E402
from ultron.server import ultron_safety, voice_modes  # noqa: E402


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(brain, "_DRAFTS", {})
    monkeypatch.setattr(brain, "_STOPPED", {})
    monkeypatch.setattr(brain, "_ACTIVE", {})
    monkeypatch.setattr(voice_modes, "_sessions", {})
    monkeypatch.setattr(brain, "_prefetch", lambda *args: None)
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "voice.db")
    app = FastAPI()
    app.include_router(brain.ultron_router)
    with TestClient(app, base_url="http://127.0.0.1") as session:
        yield session


def ask(conv, text):
    return brain.reply(conv, [{"role": "user", "content": text}])


def test_stop_discards_pending_approval_and_profile(client):
    for conv in ("a", "b"):
        ask(conv, "secretary mode")
        assert ask(conv, "remember that I like tea")[1]
    request = {"conversation_id": "a"}
    assert (
        client.post(
            "/v1/ultron/stop",
            json=request,
            headers={"Origin": "https://example.invalid"},
        ).status_code
        == 403
    )
    assert "a" in brain._DRAFTS
    for _ in range(2):
        assert client.post("/v1/ultron/stop", json=request).json() == {"stopped": True}
    assert voice_modes.current("a") is None
    assert "a" not in brain._DRAFTS
    assert "stopped" in ask("a", "yes")[0]
    assert "Remembered" in ask("b", "yes")[0]


def test_stop_before_dispatch_and_parallel_turn(client, monkeypatch):
    tool = Mock()
    monkeypatch.setattr(brain, "_run_tool", tool)

    def model(messages):
        yield "Thinking."
        return {
            "tool_calls": [
                {"id": "1", "function": {"name": "open_app", "arguments": "{}"}}
            ]
        }

    monkeypatch.setattr(brain, "_chat_stream", model)
    items = brain.reply_events(
        "c", [{"role": "user", "content": "Please help"}], local_only=False
    )
    for event in items:
        if isinstance(event, dict) and event.get("phase") == "start":
            break
    else:
        pytest.fail("Expected a tool status event")
    assert "busy" in ask("c", "yes")[0]
    brain.stop_session("c")
    assert not list(items)
    tool.assert_not_called()
    assert "c" not in brain._ACTIVE


def test_cancel_during_tool_discards_late_preview(client, monkeypatch):
    def late(conv, said):
        brain.stop_session(conv)
        brain._DRAFTS[conv] = {"kind": "pc", "say": "Late action"}
        return "Late action"

    monkeypatch.setattr(brain, "_instant", late)
    assert ask("late", "do something") == ("", False)
    assert "late" not in brain._DRAFTS


@pytest.mark.parametrize("interrupt", ["stop", "expire"])
@pytest.mark.parametrize(
    "request_text, confirmation, tool",
    [
        ("Remember that I like tea", "confirm", "remember"),
        ("Draft an email to me subject Plans message Lunch", "send", "draft_email"),
    ],
)
def test_interruption_during_permission_check_blocks_dispatch(
    client, monkeypatch, interrupt, request_text, confirmation, tool
):
    from types import SimpleNamespace

    from ultron.server import assistant_tools

    monkeypatch.setenv("GMAIL_ADDRESS", "kimfixture@mock.local")
    send = Mock()
    execute = Mock(return_value="Unexpected action")
    monkeypatch.setattr(brain, "send_email", send)
    monkeypatch.setattr(assistant_tools, "execute", execute)
    conv = "interrupted"
    assert ask(conv, request_text)[1]
    expiry = brain._DRAFTS[conv]["expires"]
    allows = voice_modes.allows
    checked = []

    def interrupt_check(session, name):
        permitted = allows(session, name)
        if session == conv and name == tool:
            checked.append(name)
            if interrupt == "stop":
                brain.stop_session(session)
            else:
                monkeypatch.setattr(
                    brain, "time", SimpleNamespace(monotonic=lambda: expiry)
                )
        return permitted

    monkeypatch.setattr(voice_modes, "allows", interrupt_check)
    result, pending = ask(conv, confirmation)
    assert checked and not pending
    execute.assert_not_called()
    send.assert_not_called()
    assert conv not in brain._ACTIVE and conv not in brain._DRAFTS
    assert not any(
        row["tool"].startswith("approved:") for row in ultron_safety.recent_actions()
    )
    if interrupt == "stop":
        assert result == ""
    else:
        assert "expired" in result
