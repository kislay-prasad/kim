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


@pytest.fixture
def tray_chat(monkeypatch):
    mouth = MagicMock(gen=1)
    tray = desktop.Brain(mouth)
    stream = MagicMock()
    monkeypatch.setattr(desktop.httpx, "stream", stream)
    response = stream.return_value.__enter__.return_value
    return tray, stream, response


def test_tray_only_reuses_completed_chat(tray_chat):
    tray, stream, response = tray_chat
    done = brain.event_frame({"type": "chat_complete"})
    response.iter_text.return_value = list("Vanakkam! வணக்கம்" + done)
    assert tray.ask("Say hello") == "Vanakkam! வணக்கம்"
    response.iter_text.return_value = ["Read the clipboard? Say yes or cancel."]
    tray.ask("What did I copy?")
    response.iter_text.return_value = ["Private document"]
    tray.ask("yes")
    response.iter_text.return_value = ["Another answer", done]
    tray.ask("Tell me more")
    sent = stream.call_args.kwargs
    assert sent["trust_env"] is False and sent["follow_redirects"] is False
    assert sent["json"]["local_only"] and sent["json"]["events"]
    assert sent["json"]["messages"] == [
        {"role": "system", "content": tray.SYSTEM},
        {"role": "user", "content": "Say hello"},
        {"role": "assistant", "content": "Vanakkam! வணக்கம்"},
        {"role": "user", "content": "Tell me more"},
    ]
    spoken = [call.args[0] for call in tray.mouth.say.call_args_list]
    assert "Private document" in spoken
    assert not any("chat_complete" in line or "\x1e" in line for line in spoken)


@pytest.mark.parametrize(
    "status",
    [
        "",
        brain.event_frame({"type": "error"}),
        brain.event_frame({"type": "tool", "name": "read", "phase": "end"}),
        '\x1e{"type":',
        "\x1e[]\n",
        "\x1e" + "x" * 4097,
    ],
)
def test_tray_drops_incomplete_or_non_chat_turns(tray_chat, status, caplog):
    tray, _, response = tray_chat
    response.iter_text.return_value = ["Private result", status]
    tray.ask("Private question")
    assert not tray.history
    assert "Private" not in caplog.text
    if status:
        response.iter_text.return_value = [
            status,
            "Private result",
            brain.event_frame({"type": "chat_complete"}),
        ]
        tray.ask("Private question")
        assert not tray.history


@pytest.mark.parametrize("reason", ["interrupted", "reset", "disconnected", "extra"])
def test_tray_drops_late_data_after_completion_frame(tray_chat, reason, caplog):
    tray, _, response = tray_chat

    def packets():
        yield "Partial reply" + brain.event_frame({"type": "chat_complete"})
        if reason == "interrupted":
            tray.mouth.gen += 1
        if reason == "reset":
            tray.reset_session()
        if reason == "disconnected":
            raise desktop.httpx.ReadError("private data")
        yield "Other reply"

    response.iter_text.return_value = packets()
    tray.ask("Question")
    assert not tray.history
    assert "private data" not in caplog.text
    if reason in {"interrupted", "reset"}:
        tray.mouth.say.assert_not_called()


def test_tray_retains_at_most_ten_pairs_until_reset(tray_chat):
    tray, _, response = tray_chat
    response.iter_text.return_value = [
        "Reply",
        brain.event_frame({"type": "chat_complete"}),
    ]
    for i in range(12):
        tray.ask(str(i))
    assert len(tray.history) == 20 and tray.history[0]["content"] == "2"
    tray.reset_session()
    assert not tray.history


def test_tray_and_server_agree_on_chat_boundary(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(brain.ultron_router)
    received = []

    def local(messages, *_):
        received.append([message["content"] for message in messages])
        yield "Local answer."

    monkeypatch.setattr(brain, "_local", local)
    monkeypatch.setattr(brain, "LOCAL_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(
        brain,
        "_instant",
        lambda _, text: "private result" if text == "action" else None,
    )
    tray = desktop.Brain(MagicMock(gen=1))
    tray.tray_epoch = brain._TRAY_EPOCH
    with TestClient(app) as client:

        def serve(method, url, **kwargs):
            assert kwargs["trust_env"] is False
            return client.stream(method, url, json=kwargs["json"])

        monkeypatch.setattr(desktop.httpx, "stream", serve)
        assert tray.ask("action") == "private result"
        assert tray.ask("first") == "Local answer."
        assert tray.ask("second") == "Local answer."
    assert received == [
        [tray.SYSTEM, "first"],
        [tray.SYSTEM, "first", "Local answer.", "second"],
    ]


@pytest.mark.parametrize("reason", ["session", "audio"])
def test_delayed_tray_approval_cannot_enter_new_turn(tray_chat, reason):
    tray, stream, _ = tray_chat
    captured = (tray.conversation_id, tray.mouth.gen)
    if reason == "session":
        tray.reset_session()
    else:
        tray.mouth.gen += 1
    assert tray.ask("yes", expected=captured) == ""
    stream.assert_not_called()
    tray.mouth.say.assert_not_called()
    assert tray.history == []


def test_current_tray_approval_keeps_original_session(tray_chat):
    tray, stream, response = tray_chat
    captured = (tray.conversation_id, tray.mouth.gen)
    response.iter_text.return_value = ["Confirmed"]
    assert tray.ask("yes", expected=captured) == "Confirmed"
    assert stream.call_args.kwargs["json"]["conversation_id"] == captured[0]


@pytest.fixture
def voice_api(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import assistant_tools, ultron_safety

    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "voice.sqlite")
    monkeypatch.setattr(brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(brain, "_DRAFTS", {})
    monkeypatch.setattr(brain, "_STOPPED", {})
    monkeypatch.setattr(brain, "_TRAY_SESSIONS", set())
    monkeypatch.setattr(brain, "_TRAY_EPOCH", "1" * 32)
    monkeypatch.setattr(assistant_tools, "_HUD_LISTENING", {"at": 0})
    monkeypatch.setattr(assistant_tools, "pop_events", lambda: [])
    app = FastAPI()
    app.include_router(brain.ultron_router)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def _voice_request(client, text, preview_id=None, *, events=True):
    response = client.post(
        "/v1/ultron/reply/stream",
        json={
            "conversation_id": "voice",
            "messages": [{"role": "user", "content": text}],
            "events": events,
            "preview_id": preview_id,
        },
    )
    assert response.status_code == 200
    return list(desktop._tray_parts([response.text]))


@pytest.mark.parametrize("reason", ["missing", "replaced", "plain", "nonstream"])
def test_only_matching_stream_preview_can_authorize(voice_api, reason):
    from ultron.server import assistant_tools

    first = _voice_request(voice_api, "Remember that I like tea")
    assert first[-1]["type"] == "approval_preview"
    receipt = first[-1]["id"]
    if reason == "replaced":
        other = _voice_request(voice_api, "Remember that I like coffee")
        assert other[-1]["id"] != receipt
    if reason == "nonstream":
        answer, pending = brain.reply("voice", [{"role": "user", "content": "yes"}])
        assert not pending
    else:
        (answer,) = _voice_request(
            voice_api,
            "yes",
            None if reason == "missing" else receipt,
            events=reason != "plain",
        )
    assert "Nothing was approved" in answer
    assert not brain._DRAFTS and not assistant_tools.memory_facts()


def test_disconnected_stream_discards_pending_preview(voice_api):
    items = brain.reply_events(
        "voice",
        [{"role": "user", "content": "Remember that I like tea"}],
        bind_preview=True,
    )
    assert "Say yes" in next(items)
    items.close()
    assert "voice" not in brain._DRAFTS and "voice" not in brain._ACTIVE


def test_tray_confirmation_matches_only_the_received_preview(voice_api, monkeypatch):
    from ultron.server import assistant_tools, ultron_safety

    def serve(method, url, **kwargs):
        return voice_api.stream(method, url, json=kwargs["json"])

    monkeypatch.setattr(desktop.httpx, "stream", serve)
    tray = desktop.Brain(MagicMock(gen=1))
    tray.tray_epoch = voice_api.get("/v1/ultron/events?client=desktop").json()[
        "tray_epoch"
    ]
    assert "Say yes" in tray.ask("Remember that I like tea")
    receipt = tray.preview_id
    assert receipt and receipt not in str(tray.mouth.say.call_args_list)
    captured = (tray.conversation_id, tray.mouth.gen, receipt)
    assert "Say yes" in tray.ask("Remember that I like coffee")
    assert tray.preview_id and tray.preview_id != receipt
    assert tray.ask("yes", expected=captured) == ""
    assert not assistant_tools.memory_facts()
    current = (tray.conversation_id, tray.mouth.gen, tray.preview_id)
    assert "Remembered" in tray.ask("yes", expected=current)
    assert tray.ask("yes", expected=current) == ""
    assert tray.preview_id is None and not tray.history
    assert assistant_tools.memory_facts() == ["I like coffee"]
    assert receipt not in str(ultron_safety.recent_actions())


@pytest.mark.parametrize("fault", ["broken", "extra", "reset", "malformed"])
def test_tray_rejects_incomplete_preview_delivery(tray_chat, fault):
    tray, _, response = tray_chat

    def packets():
        yield "Read the clipboard?"
        yield brain.event_frame(
            {
                "type": "approval_preview",
                "id": "bad" if fault == "malformed" else "a" * 32,
            }
        )
        if fault == "broken":
            raise desktop.httpx.ReadError("disconnected")
        if fault == "extra":
            yield "more"
        if fault == "reset":
            tray.reset_session()

    response.iter_text.return_value = packets()
    tray.ask("read my clipboard")
    assert tray.preview_id is None
    assert not tray.history


def test_rich_confirmation_cannot_authorize_plain_draft(voice_api):
    from ultron.server import assistant_tools

    (prompt,) = _voice_request(voice_api, "Remember that I like tea", events=False)
    assert "Say yes" in prompt
    (answer,) = _voice_request(voice_api, "yes")
    assert "Nothing was approved" in answer
    assert not brain._DRAFTS and not assistant_tools.memory_facts()


def test_hud_invalidates_tray_even_if_it_misses_both_polls(voice_api):
    from ultron.server import assistant_tools

    path = "/v1/ultron/events?client=desktop"
    epoch = voice_api.get(path).json()["tray_epoch"]
    assert epoch
    body = {"conversation_id": "old", "events": True, "tray_epoch": epoch}

    def send(text):
        body["messages"] = [{"role": "user", "content": text}]
        return voice_api.post("/v1/ultron/reply/stream", json=body).text

    assert "Say yes" in send("Remember that I like tea")
    body["preview_id"] = brain._DRAFTS["old"]["preview_id"]
    claim = "/v1/ultron/microphone"
    assert (
        voice_api.post(
            claim, json={}, headers={"origin": "https://invalid.example"}
        ).status_code
        == 403
    )
    assert "old" in brain._DRAFTS
    assert voice_api.post(claim, json={}).json()["listening"]
    assert "old" not in brain._DRAFTS
    assert voice_api.get(path).json()["tray_epoch"] is None
    assert "stopped" in send("yes")
    assert not assistant_tools.memory_facts()
    assistant_tools._HUD_LISTENING["at"] -= 9
    fresh = voice_api.get(path).json()["tray_epoch"]
    assert fresh and fresh != epoch
    body.update(conversation_id="fresh", preview_id=None)
    assert "stopped" in send("Remember that I like tea")
    body.update(tray_epoch=fresh)
    assert "Say yes" in send("Remember that I like tea")
    assert "fresh" in brain._DRAFTS


def test_hud_cancels_active_tray_before_issuing_receipt(voice_api):
    stream = brain.reply_events(
        "live",
        [{"role": "user", "content": "Remember that I like tea"}],
        bind_preview=True,
        tray_epoch=brain._TRAY_EPOCH,
    )
    assert "Say yes" in next(stream)
    assert voice_api.get("/v1/ultron/events?client=hud&listening=true").json()[
        "hud_listening"
    ]
    assert brain._ACTIVE["live"].is_set()
    assert not list(stream)
    assert "live" not in brain._DRAFTS
