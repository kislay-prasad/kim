"""Product policy tests use real registry lookups with inert audio backends."""

from unittest.mock import Mock

import pytest

from ultron.core.config import UltronConfig
from ultron.core.registry import SpeechRegistry, TTSRegistry
from ultron.speech._discovery import get_speech_backend
from ultron.speech._tts_discovery import get_tts_backend
from ultron.speech.faster_whisper import FasterWhisperBackend
from ultron.speech.kokoro_tts import KokoroTTSBackend


@pytest.fixture
def blocked(monkeypatch):
    for name in (
        "OPENAI_API_KEY",
        "DEEPGRAM_API_KEY",
        "CARTESIA_API_KEY",
        "ELEVENLABS_API_KEY",
    ):
        monkeypatch.setenv(name, "inert-test-value")
    constructor = Mock()
    constructor.return_value.health.return_value = True
    for registry, names in [
        (SpeechRegistry, ("openai", "deepgram", "custom")),
        (TTSRegistry, ("cartesia", "elevenlabs", "openai_tts", "custom")),
    ]:
        for name in names:
            registry.register_value(name, constructor)
    return constructor


@pytest.mark.parametrize("preferred", ["auto", "openai", "deepgram", "custom"])
@pytest.mark.parametrize("raises", [True, False])
def test_stt_failure_never_constructs_external_client(
    blocked, monkeypatch, preferred, raises
):
    config = UltronConfig()
    config.speech.backend = preferred
    SpeechRegistry.register_value("faster-whisper", FasterWhisperBackend)
    check = Mock(return_value=False, side_effect=OSError("offline") if raises else None)
    monkeypatch.setattr(FasterWhisperBackend, "health", check)
    assert get_speech_backend(config) is None
    assert check.call_count == int(preferred == "auto")
    blocked.assert_not_called()


@pytest.mark.parametrize(
    "preferred", ["kokoro", "cartesia", "elevenlabs", "openai_tts", "custom"]
)
def test_synthesis_failure_stays_local(blocked, monkeypatch, preferred):
    TTSRegistry.register_value("kokoro", KokoroTTSBackend)
    monkeypatch.setattr(KokoroTTSBackend, "health", lambda _: False)
    assert get_tts_backend(preferred) is None
    assert get_tts_backend(preferred, attempted={"kokoro"}) is None
    blocked.assert_not_called()


def test_healthy_local_models_are_available(blocked, monkeypatch):
    SpeechRegistry.register_value("faster-whisper", FasterWhisperBackend)
    TTSRegistry.register_value("kokoro", KokoroTTSBackend)
    monkeypatch.setattr(FasterWhisperBackend, "health", lambda _: True)
    monkeypatch.setattr(KokoroTTSBackend, "health", lambda _: True)
    config = UltronConfig()
    config.speech.backend = "auto"
    assert isinstance(get_speech_backend(config), FasterWhisperBackend)
    assert isinstance(get_tts_backend(), KokoroTTSBackend)
    blocked.assert_not_called()


@pytest.mark.parametrize(
    "registry,key", [(SpeechRegistry, "faster-whisper"), (TTSRegistry, "kokoro")]
)
def test_untrusted_replacement_cannot_use_local_key(registry, key):
    constructor = Mock()
    registry.register_value(key, constructor)
    with pytest.raises(KeyError):
        registry.create(key)
    constructor.assert_not_called()


@pytest.mark.parametrize(
    "backend", ["openai", "openai_tts", "elevenlabs", "cartesia", "custom"]
)
def test_audio_tool_refuses_external_output(blocked, backend, tmp_path):
    from ultron.tools.text_to_speech import TextToSpeechTool

    result = TextToSpeechTool().execute(
        text="private text", voice_id="test", backend=backend, output_dir=str(tmp_path)
    )
    assert not result.success
    assert "private text" not in result.content
    assert not list(tmp_path.iterdir())
    blocked.assert_not_called()
