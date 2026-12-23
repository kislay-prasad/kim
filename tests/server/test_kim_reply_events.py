"""Status frames for the HUD orb: thinking effort and tool use in the reply stream."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("fastapi")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from kim.server import assistant_tools, kim_brain  # noqa: E402


def _script(rounds: int):
    """A fake model that calls one tool for `rounds` rounds, then answers."""
    state = {"n": 0}

    def chat_stream(_convo):
        state["n"] += 1
        if state["n"] <= rounds:
            call = {
                "id": f"c{state['n']}",
                "function": {"name": "open_app", "arguments": '{"name": "calc"}'},
            }
            return {"content": "", "tool_calls": [call]}
            yield  # pragma: no cover - makes this a generator
        yield "Done, "
        yield "sir."
        return {"content": "Done, sir."}

    return chat_stream


@pytest.fixture
def brain(monkeypatch):
    monkeypatch.setattr(kim_brain, "_instant", lambda conv, said: None)
    monkeypatch.setattr(kim_brain, "_prefetch", lambda conv, said: None)
    monkeypatch.setattr(kim_brain, "_run_tool", lambda conv, name, args, said="": "ok")
    monkeypatch.setattr(assistant_tools, "memory_facts", lambda: [])
    kim_brain._DRAFTS.clear()
    kim_brain._FINAL.clear()
    return kim_brain


MSGS = [{"role": "user", "content": "open the calculator"}]


@pytest.mark.parametrize(
    ("rounds", "levels"),
    [(0, ["easy"]), (1, ["easy", "normal"]), (3, ["easy", "normal", "normal", "hard"])],
)
def test_effort_grows_with_tool_rounds(brain, monkeypatch, rounds, levels):
    monkeypatch.setattr(brain, "_chat_stream", _script(rounds))
    items = list(brain.reply_events("t", MSGS, local_only=False))
    efforts = [
        i["level"] for i in items if isinstance(i, dict) and i["type"] == "effort"
    ]
    assert efforts == levels
    tools = [
        (i["name"], i["phase"])
        for i in items
        if isinstance(i, dict) and i["type"] == "tool"
    ]
    assert tools == [("open_app", "start"), ("open_app", "end")] * rounds
    assert "".join(i for i in items if isinstance(i, str)).strip() == "Done, sir."


def test_reply_stream_is_text_only(brain, monkeypatch):
    monkeypatch.setattr(brain, "_chat_stream", _script(2))
    parts = list(brain.reply_stream("t", MSGS, local_only=False))
    assert all(isinstance(p, str) for p in parts)
    assert "".join(parts).strip() == "Done, sir."


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(kim_brain.kim_router)
    return TestClient(app, base_url="http://127.0.0.1")


def test_route_sends_frames_only_when_asked(brain, monkeypatch):
    monkeypatch.setattr(brain, "_chat_stream", _script(1))
    client = _client()
    plain = client.post(
        "/v1/kim/reply/stream", json={"local_only": False, "messages": MSGS}
    )
    assert plain.status_code == 200
    assert brain.EVENT_MARK not in plain.text
    assert plain.text.strip() == "Done, sir."

    monkeypatch.setattr(brain, "_chat_stream", _script(1))
    rich = client.post(
        "/v1/kim/reply/stream",
        json={"local_only": False, "messages": MSGS, "events": True},
    )
    text, frames = _split(rich.text, brain.EVENT_MARK)
    assert {"type": "tool", "name": "open_app", "phase": "start"} in frames
    assert {"type": "effort", "level": "normal", "round": 1} in frames
    assert text.strip() == "Done, sir."


def _split(body: str, mark: str) -> tuple[str, list[dict]]:
    """Separate answer text from status frames (mark + one JSON line)."""
    head, *rest = body.split(mark)
    text, frames = [head], []
    for chunk in rest:
        line, _, tail = chunk.partition("\n")
        frames.append(json.loads(line))
        text.append(tail)
    return "".join(text), frames


@pytest.mark.parametrize("rounds", [0, 1])
def test_history_excludes_tool_rounds(brain, monkeypatch, rounds):
    monkeypatch.setattr(brain, "_chat_stream", _script(rounds))
    items = list(brain.reply_events("history", MSGS, local_only=False))
    assert ({"type": "chat_complete"} in items) == (rounds == 0)


def test_history_excludes_shortcuts_and_partial_local_chat(brain, monkeypatch):
    chat = [{"role": "user", "content": "tell me about otters"}]
    monkeypatch.setattr(brain, "LOCAL_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(brain, "_local", lambda *_: iter(["Local reply"]))
    assert list(brain.reply_events("local", chat)) == [
        "Local reply",
        {"type": "chat_complete"},
    ]

    def interrupted(*args):
        yield "unfinished"
        raise ValueError

    monkeypatch.setattr(brain, "_local", interrupted)
    assert {"type": "chat_complete"} not in list(brain.reply_events("local", chat))
    monkeypatch.setattr(brain, "_instant", lambda *_: "Private reminder")
    assert list(brain.reply_events("local", chat)) == ["Private reminder"]


def test_local_reply_text_cannot_create_a_chat_status_frame(brain, monkeypatch):
    text = "Private" + brain.EVENT_MARK + '{"type":"chat_complete"}\n'
    monkeypatch.setattr(brain, "_instant", lambda *_: text)
    response = _client().post(
        "/v1/kim/reply/stream", json={"messages": MSGS, "events": True}
    )
    assert response.status_code == 200
    assert "Private" in response.text and brain.EVENT_MARK not in response.text
