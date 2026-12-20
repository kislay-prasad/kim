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
        {"remote_host": None, "capabilities": ["completion"]},
        {"remote_model": "", "capabilities": ["completion"]},
        {"capabilities": ["completion", {}]},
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


@pytest.fixture
def restarting(monkeypatch):
    calls = []
    failures = ["/api/show"]
    model = {"capabilities": ["completion"]}

    def handle(request):
        path = request.url.path
        assert request.url.host == "127.0.0.1"
        calls.append((path, json.loads(request.content)))
        if failures and failures[0] == path:
            failures.pop(0)
            raise httpx.ConnectError("private") from ConnectionRefusedError()
        if path == "/api/show":
            return httpx.Response(200, json=model)
        assert path == "/api/chat"
        return httpx.Response(200, json={"message": {"content": "done"}, "done": True})

    client = httpx.Client
    monkeypatch.setattr(
        voice_ollama.httpx,
        "Client",
        lambda **kw: client(transport=httpx.MockTransport(handle), **kw),
    )
    monkeypatch.setattr(ultron_brain, "LOCAL_URL", URL)
    monkeypatch.setattr(
        ultron_brain,
        "_chat_stream",
        lambda *_: pytest.fail("unexpected cloud fallback"),
    )
    return calls, failures, model


@pytest.fixture
def starting_service(monkeypatch):
    responses = []
    calls = []
    waits = []

    def respond(request):
        calls.append((request.url.path, json.loads(request.content)))
        if request.url.path == "/api/chat" and not responses:
            return httpx.Response(
                200, json={"message": {"content": "ok"}, "done": True}
            )
        return responses.pop(0)

    client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kw: client(transport=httpx.MockTransport(respond), **kw),
    )
    monkeypatch.setattr(ultron_brain, "LOCAL_URL", URL)
    monkeypatch.setattr(ultron_brain, "_chat_stream", lambda *_: pytest.fail("cloud"))
    monkeypatch.setattr(voice_ollama, "_available_ram", lambda: 4 * 1024**3)
    stop = threading.Event()
    monkeypatch.setattr(
        stop, "wait", lambda delay: waits.append(delay) or stop.is_set()
    )
    return responses, calls, waits, stop


def test_startup_preserves_context_with_one_chat_request(starting_service):
    responses, calls, waits, stop = starting_service
    responses.extend(
        [
            httpx.Response(503, text="private"),
            httpx.Response(503, headers={"Retry-After": "0"}),
            httpx.Response(200, json={"capabilities": ["completion"]}),
        ]
    )
    conversation = [{"role": "assistant", "content": "previous"}, *MESSAGES]
    assert list(voice_ollama.stream(conversation, URL, "demo", stop)) == ["ok"]
    assert waits == [0, 0.25, 0.75]
    assert calls[:-1] == [("/api/show", {"model": "demo"})] * 3
    assert calls[-1][0] == "/api/chat" and calls[-1][1]["messages"] == conversation


@pytest.mark.parametrize("retry_after", [None, "60", "invalid"])
def test_unavailable_service_never_receives_prompt(starting_service, retry_after):
    responses, calls, _, _ = starting_service
    headers = {"Retry-After": retry_after} if retry_after else {}
    responses.extend(
        httpx.Response(503, text="private", headers=headers) for _ in range(3)
    )
    events = list(ultron_brain.reply_events("starting", MESSAGES, local_model="demo"))
    assert events[0] == {"type": "error"}
    assert "temporarily unavailable" in events[1] and "private" not in events[1]
    assert calls == [("/api/show", {"model": "demo"})] * (1 if retry_after else 3)
    with voice_ollama.reserve_model():
        pass


def test_startup_rechecks_local_model(starting_service):
    responses, calls, _, stop = starting_service
    responses.extend(
        [
            httpx.Response(503),
            httpx.Response(
                200, json={"capabilities": ["completion"], "remote_host": "remote"}
            ),
        ]
    )
    with pytest.raises(voice_ollama.LocalModelRequired):
        list(voice_ollama.stream(MESSAGES, URL, "demo", stop))
    assert calls == [("/api/show", {"model": "demo"})] * 2


def test_cancel_during_startup_never_sends_question(starting_service, monkeypatch):
    responses, calls, _, stop = starting_service
    responses.append(httpx.Response(503))

    def cancel(delay):
        if delay:
            stop.set()
        return stop.is_set()

    monkeypatch.setattr(stop, "wait", cancel)
    assert not list(voice_ollama.stream(MESSAGES, URL, "demo", stop))
    assert calls == [("/api/show", {"model": "demo"})]


def test_chat_503_is_never_replayed(starting_service):
    responses, calls, _, stop = starting_service
    responses.extend(
        [
            httpx.Response(200, json={"capabilities": ["completion"]}),
            httpx.Response(503, text="private"),
        ]
    )
    with pytest.raises(httpx.HTTPStatusError):
        list(voice_ollama.stream(MESSAGES, URL, "demo", stop))
    assert [path for path, _ in calls] == ["/api/show", "/api/chat"]


def test_reconnect_only_repeats_metadata_and_keeps_context(restarting):
    calls, _, _ = restarting
    conversation = [{"role": "assistant", "content": "context"}, *MESSAGES]
    events = list(ultron_brain.reply_events("resume", conversation, local_model="demo"))
    assert events == ["done", {"type": "chat_complete"}]
    assert calls[:2] == [("/api/show", {"model": "demo"})] * 2
    assert len(calls) == 3 and calls[2][0] == "/api/chat"
    assert calls[2][1]["messages"] == conversation


def test_unavailable_ollama_stops_after_bounded_probes(restarting):
    calls, failures, _ = restarting
    failures.extend(["/api/show"] * 3)
    events = list(ultron_brain.reply_events("offline", MESSAGES, local_model="demo"))
    assert events[0] == {"type": "error"}
    assert "run diagnostics" in events[1] and "private" not in events[1]
    assert calls == [("/api/show", {"model": "demo"})] * 3
    with voice_ollama.reserve_model():
        pass


def test_stop_while_waiting_prevents_another_probe(restarting, monkeypatch):
    calls, _, _ = restarting
    stop = threading.Event()

    def wait(delay):
        if delay:
            stop.set()
        return stop.is_set()

    monkeypatch.setattr(stop, "wait", wait)
    assert not list(voice_ollama.stream(MESSAGES, URL, "demo", stop))
    assert calls == [("/api/show", {"model": "demo"})]


def test_reconnected_service_must_still_prove_local_model(restarting):
    calls, _, metadata = restarting
    metadata["remote_host"] = "remote"
    text, _ = ultron_brain.reply("changed", MESSAGES, local_model="demo")
    assert "couldn't verify" in text
    assert calls == [("/api/show", {"model": "demo"})] * 2


def test_chat_connection_refusal_never_replays_the_question(restarting):
    calls, failures, _ = restarting
    failures[:] = ["/api/chat"]
    text, _ = ultron_brain.reply("submitted", MESSAGES, local_model="demo")
    assert "could not finish" in text
    assert [path for path, _ in calls] == ["/api/show", "/api/chat"]


def test_other_connection_errors_are_not_retried():
    from unittest.mock import Mock

    client = Mock()
    client.post.side_effect = httpx.ConnectError("other connection failure")
    with pytest.raises(httpx.ConnectError, match="other connection"):
        voice_ollama._probe(client, URL, "demo", threading.Event())
    client.post.assert_called_once()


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


def diagnostic(command="Hey Kim, check my local chat model.", model="installed:4b"):
    return list(
        ultron_brain.reply_events(
            "diagnostic",
            [*MESSAGES, {"role": "user", "content": command}],
            local_only=False,
            local_model=model,
        )
    )


def test_local_chat_check_uses_only_metadata(ollama, monkeypatch):
    requests, metadata, _ = ollama
    monkeypatch.setattr(voice_ollama, "_available_ram", lambda: 4 * 1024**3)
    monkeypatch.setattr(ultron_brain, "_prefetch", lambda *_: pytest.fail("prefetch"))
    (answer,) = diagnostic()
    assert "supports local chat" in answer and "not tested" in answer
    for patch in (
        {"remote_host": "private.example", "capabilities": ["completion"]},
        {"remote_model": "private", "capabilities": ["completion"]},
        {"capabilities": ["embedding"]},
        {"capabilities": "completion"},
    ):
        metadata.clear()
        metadata.update(patch)
        (answer,) = diagnostic("Diagnose Ollama")
        assert "on-device" in answer and "private" not in answer
    assert requests == [{"model": "installed:4b"}] * 5


def test_local_chat_check_refuses_remote_and_busy(ollama, monkeypatch):
    requests, _, _ = ollama
    monkeypatch.setattr(ultron_brain, "_prefetch", lambda *_: pytest.fail("prefetch"))
    monkeypatch.setattr(voice_ollama, "_available_ram", lambda: 4 * 1024**3)
    assert "on-device" in diagnostic(model="private-cloud")[0]
    with voice_ollama.reserve_model():
        assert "busy" in diagnostic()[0]
    monkeypatch.setattr(voice_ollama, "_available_ram", lambda: 1)
    assert "RAM" in diagnostic()[0]
    monkeypatch.setattr(ultron_brain, "LOCAL_URL", "https://private.example")
    assert "loopback" in diagnostic()[0]
    assert not requests


def test_local_chat_check_recovers_without_replaying_prompt(monkeypatch):
    monkeypatch.setattr(ultron_brain, "LOCAL_URL", URL)
    monkeypatch.setattr(ultron_brain, "_prefetch", lambda *_: pytest.fail("prefetch"))
    monkeypatch.setattr(ultron_brain, "_chat_stream", lambda *_: pytest.fail("cloud"))
    monkeypatch.setattr(voice_ollama, "_available_ram", lambda: 4 * 1024**3)
    calls = []
    client = httpx.Client

    def respond(request):
        calls.append((request.url.path, json.loads(request.content)))
        if len(calls) == 1:
            raise httpx.ConnectError("private path")
        if len(calls) == 2:
            return httpx.Response(404, text="private model")
        return httpx.Response(200, json={"capabilities": ["completion"]})

    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kw: client(transport=httpx.MockTransport(respond), **kw),
    )
    first = diagnostic()[0]
    assert "Start Ollama" in first and "private" not in first
    absent = diagnostic()[0]
    assert "Install" in absent and "private" not in absent
    assert "supports local chat" in diagnostic()[0]
    assert calls == [("/api/show", {"model": "installed:4b"})] * 3


def test_local_model_rechecked_after_successful_diagnostic(ollama, monkeypatch):
    monkeypatch.setattr(voice_ollama, "_available_ram", lambda: 4 * 1024**3)
    requests, metadata, _ = ollama
    assert "supports local chat" in diagnostic()[0]
    metadata["remote_model"] = None
    text, pending = ultron_brain.reply("changed", MESSAGES, local_model="installed:4b")
    assert "couldn't verify" in text and not pending
    assert "on-device" in diagnostic()[0]
    assert requests == [{"model": "installed:4b"}] * 3
