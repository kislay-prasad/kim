"""Online model services are opt-in: off until the owner turns one on."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from ultron.core import online_services as online  # noqa: E402
from ultron.core.types import Message, Role  # noqa: E402
from ultron.engine.cloud import CloudEngine  # noqa: E402
from ultron.server import cloud_router  # noqa: E402
from ultron.server import ultron_brain as brain  # noqa: E402

MODELS = {
    "openai": "gpt-4o",
    "anthropic": "claude-sonnet-4-6",
    "google": "gemini-2.5-flash",
    "openrouter": "openrouter/auto",
    "atlascloud": "atlascloud/openai/gpt-4.1-mini",
    "minimax": "MiniMax-M2",
    "deepseek": "deepseek-chat",
}
HELLO = [Message(role=Role.USER, content="hello")]


@pytest.fixture(autouse=True)
def fresh_state(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path))
    for name in ("OPENAI", "ANTHROPIC", "GEMINI", "OPENROUTER", "MINIMAX"):
        monkeypatch.setenv(f"{name}_API_KEY", "dummy-key")


def test_every_service_starts_off_even_with_a_key():
    assert not any(row["enabled"] for row in online.status())


def test_turning_one_on_leaves_the_others_off():
    online.set_enabled("openai", True)
    assert [r["id"] for r in online.status() if r["enabled"]] == ["openai"]
    online.set_enabled("openai", False)
    assert not online.is_enabled("openai")


def test_unknown_service_is_rejected():
    with pytest.raises(ValueError):
        online.set_enabled("somebody-else", True)


def test_damaged_settings_file_means_off():
    online.set_enabled("openai", True)
    online._path().write_text("{not json", encoding="utf-8")
    assert not online.is_enabled("openai")


@pytest.mark.parametrize("model", [v for k, v in MODELS.items() if k != "deepseek"])
def test_direct_router_refuses_a_service_that_is_off(model):
    async def run():
        async for _ in cloud_router.stream_cloud(model, HELLO):
            pass

    with patch("httpx.AsyncClient", side_effect=AssertionError("network")):
        with pytest.raises(online.OnlineServiceOff):
            asyncio.run(run())


@pytest.mark.parametrize("model", [*MODELS.values(), "codex/gpt-5"])
def test_engine_refuses_every_call_shape_when_off(model):
    engine = CloudEngine.__new__(CloudEngine)

    async def drain(method):
        async for _ in method(HELLO, model=model):
            pass

    with pytest.raises(online.OnlineServiceOff):
        engine.generate(HELLO, model=model)
    for method in (engine.stream, engine.stream_full):
        with pytest.raises(online.OnlineServiceOff):
            asyncio.run(drain(method))


def test_openai_image_audio_and_speech_need_the_switch():
    from ultron.speech.openai_tts import OpenAITTSBackend
    from ultron.speech.openai_whisper import OpenAIWhisperBackend
    from ultron.tools.audio_tool import AudioTranscribeTool
    from ultron.tools.image_tool import ImageGenerateTool

    with patch("openai.OpenAI", side_effect=AssertionError("network"), create=True):
        image = ImageGenerateTool().execute(prompt="a cat")
    assert not image.success and "turned off" in image.content
    assert OpenAITTSBackend().health() is False
    with pytest.raises(online.OnlineServiceOff):
        OpenAITTSBackend().synthesize("hello")
    with pytest.raises(online.OnlineServiceOff):
        OpenAIWhisperBackend().transcribe(b"")
    assert AudioTranscribeTool is not None


def _app(model="qwen3.5:4b", agent=None):
    from tests.server.test_routes import _make_engine, _test_config
    from ultron.server.app import create_app

    engine = _make_engine(models=[model])
    engine.engine_id = "ollama"
    engine.is_cloud = False
    config = _test_config()
    config.agent.context_from_memory = True
    memory = MagicMock()
    app = create_app(engine, model, config=config, agent=agent, memory_backend=memory)
    return app, engine, memory


def _chat(app, model):
    return TestClient(app).post(
        "/v1/chat/completions",
        json={
            "model": model,
            "messages": [{"role": "user", "content": "hello"}],
            "stream": True,
        },
    )


def test_online_chat_that_is_off_says_so_and_never_falls_back():
    app, engine, _ = _app()
    response = _chat(app, "gpt-4o")
    assert "turned off" in response.text
    assert "Hello" not in response.text  # the local engine's canned reply
    engine.generate.assert_not_called()


def test_online_chat_skips_local_agent_memory_and_persona():
    agent = MagicMock()
    agent._tools = [MagicMock()]
    app, engine, _ = _app(agent=agent)
    sent = []

    async def fake(model, messages, *args):
        sent.extend(messages)
        yield "hi"

    online.set_enabled("openai", True)
    with patch("ultron.server.cloud_router.stream_cloud", fake):
        with patch(
            "ultron.tools.storage.context.inject_context",
            side_effect=AssertionError("memory sent online"),
        ) as inject:
            response = _chat(app, "gpt-4o")

    assert '"content":"hi"' in response.text
    assert [(m.role, m.content) for m in sent] == [(Role.USER, "hello")]
    inject.assert_not_called()
    agent.run.assert_not_called()
    engine.generate.assert_not_called()


def test_switch_endpoint_reads_writes_and_blocks_other_websites(monkeypatch):
    monkeypatch.setattr(brain, "_DESKTOP_SESSION", "")
    app = fastapi.FastAPI()
    app.include_router(brain.ultron_router)
    client = TestClient(app, base_url="http://127.0.0.1")
    url = "/v1/ultron/online-services"

    assert not any(r["enabled"] for r in client.get(url).json()["services"])
    on = {"service": "anthropic", "enabled": True}
    foreign = client.post(url, json=on, headers={"origin": "https://evil.invalid"})
    assert foreign.status_code == 403
    assert not online.is_enabled("anthropic")
    assert client.post(url, json=on).status_code == 200
    assert online.is_enabled("anthropic")
    bad = client.post(url, json={"service": "nope", "enabled": True})
    assert bad.status_code == 400
