"""Drive native Ollama streaming using a fake HTTP transport."""

import json
import threading

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import ultron_brain, voice_ollama  # noqa: E402

MESSAGES = [{"role": "user", "content": "private story"}]
URL = "http://127.0.0.1:11434"


@pytest.fixture
def ollama(monkeypatch):
    requests = []
    metadata = {"capabilities": ["completion", "thinking"]}
    packets = [
        {"message": {"content": "Part one. "}},
        {"message": {"content": "Part two."}, "done": True},
    ]

    def respond(request):
        assert request.url.host == "127.0.0.1"
        requests.append(json.loads(request.content))
        if request.url.path == "/api/show":
            return httpx.Response(200, json=metadata)
        assert request.url.path == "/api/chat"
        return httpx.Response(200, text="\n".join(map(json.dumps, packets)))

    client = httpx.Client

    def factory(**kwargs):
        assert kwargs == {"trust_env": False, "follow_redirects": False}
        return client(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(voice_ollama.httpx, "Client", factory)
    monkeypatch.setattr(ultron_brain, "LOCAL_URL", URL)
    monkeypatch.setattr(
        ultron_brain, "_chat_stream", lambda *_: pytest.fail("unexpected fallback")
    )
    return requests, metadata, packets


def test_server_choice_overrides_request(ollama):
    requests, _, _ = ollama
    app = FastAPI()
    app.state.engine_name = "ollama"
    app.state.model = "installed:4b"
    app.include_router(ultron_brain.ultron_router)
    with TestClient(app, base_url="http://localhost") as client:
        response = client.post(
            "/v1/ultron/reply/stream",
            json={"messages": MESSAGES, "local_model": "other"},
        )
    assert response.text == "Part one. Part two."
    assert requests[0] == {"model": "installed:4b"}
    assert requests[1]["model"] == "installed:4b"
    assert requests[1]["think"] is False


def test_midstream_stop_drops_remaining_tokens(ollama):
    cancel = threading.Event()
    stream = voice_ollama.stream(MESSAGES, URL, "demo", cancel)
    assert next(stream) == "Part one. "
    cancel.set()
    assert list(stream) == []


@pytest.mark.parametrize(
    "details",
    [
        {},
        {"remote_model": "remote", "capabilities": ["completion"]},
        {"remote_host": "host", "capabilities": ["completion"]},
    ],
)
def test_unverified_model_receives_no_transcript(ollama, details):
    requests, metadata, _ = ollama
    metadata.clear()
    metadata.update(details)
    text, _ = ultron_brain.reply("local", MESSAGES, local_model="demo")
    assert "couldn't verify" in text
    assert requests == [{"model": "demo"}]


def test_incomplete_stream_reports_failure_without_retry(ollama):
    requests, _, packets = ollama
    packets.pop()
    text, _ = ultron_brain.reply("local", MESSAGES, local_model="demo")
    assert "Part one" in text and "could not finish" in text
    assert len(requests) == 2


def test_busy_chat_never_queues_or_switches_providers(ollama):
    requests, _, _ = ollama
    with voice_ollama.reserve_model():
        text, pending = ultron_brain.reply("busy", MESSAGES, local_model="demo")
        assert "busy" in text and not pending
        assert not requests
    assert "Part two" in ultron_brain.reply("busy", MESSAGES, local_model="demo")[0]


def test_close_and_transport_errors_release_model_slot(ollama):
    _, _, packets = ollama
    stream = voice_ollama.stream(MESSAGES, URL, "demo", threading.Event())
    assert next(stream) == "Part one. "
    with pytest.raises(voice_ollama.ModelBusy), voice_ollama.reserve_model():
        pytest.fail("An active stream must own its slot")
    stream.close()
    packets[:] = [{"error": "simulated model error"}]
    with pytest.raises(ValueError, match="Invalid Ollama"):
        list(voice_ollama.stream(MESSAGES, URL, "demo", threading.Event()))
    with voice_ollama.reserve_model():
        pass


def test_cancelled_chat_takes_no_slot_and_sends_no_data(ollama):
    requests, _, _ = ollama
    stopped = threading.Event()
    stopped.set()
    with voice_ollama.reserve_model():
        assert not list(voice_ollama.stream(MESSAGES, URL, "demo", stopped))
    assert not requests


@pytest.mark.parametrize("amount", [0, 2 * 1024**3 - 1, -1, None])
def test_memory_floor_blocks_requests_and_releases_slot(ollama, monkeypatch, amount):
    requests, _, _ = ollama
    monkeypatch.setattr(voice_ollama, "_available_ram", lambda: amount)
    events = list(ultron_brain.reply_events("pressure", MESSAGES, local_model="demo"))
    assert events[0] == {"type": "error"}
    assert "RAM" in events[1] and "private" not in events[1]
    assert not requests
    monkeypatch.setattr(voice_ollama, "_available_ram", lambda: 2 * 1024**3)
    assert "Part two" in ultron_brain.reply("pressure", MESSAGES, local_model="demo")[0]
    assert len(requests) == 2


def test_unknown_capacity_does_not_leak_system_errors(ollama, monkeypatch):
    def broken():
        raise OSError("private device information")

    monkeypatch.setattr(voice_ollama, "_available_ram", broken)
    text, pending = ultron_brain.reply("unknown", MESSAGES, local_model="demo")
    assert "check available RAM" in text and "private" not in text
    assert not pending and not ollama[0]
