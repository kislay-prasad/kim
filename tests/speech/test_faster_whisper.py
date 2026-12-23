"""Tests for Faster-Whisper speech backend."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from ultron.core.registry import SpeechRegistry
from ultron.speech.faster_whisper import FasterWhisperBackend


@pytest.fixture(autouse=True)
def _register_faster_whisper():
    """Re-register after any registry clear."""
    if not SpeechRegistry.contains("faster-whisper"):
        SpeechRegistry.register_value("faster-whisper", FasterWhisperBackend)


def test_faster_whisper_backend_registers():
    """Backend registers itself in SpeechRegistry."""
    assert SpeechRegistry.contains("faster-whisper")


def test_faster_whisper_transcribe(cached_model):
    """Transcribe returns a TranscriptionResult."""
    from ultron.speech._stubs import TranscriptionResult

    mock_model = MagicMock()
    mock_segment = MagicMock()
    mock_segment.text = " Hello world"
    mock_segment.start = 0.0
    mock_segment.end = 1.2
    mock_segment.avg_logprob = -0.3

    mock_info = MagicMock()
    mock_info.language = "en"
    mock_info.language_probability = 0.95
    mock_info.duration = 1.5

    mock_model.transcribe.return_value = ([mock_segment], mock_info)

    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        return_value=mock_model,
    ):
        from ultron.speech.faster_whisper import FasterWhisperBackend

        backend = FasterWhisperBackend(model_size="base", device="cpu")
        result = backend.transcribe(b"fake audio bytes")

        assert isinstance(result, TranscriptionResult)
        assert result.text == "Hello world"
        assert result.language == "en"
        assert result.duration_seconds == 1.5


def test_faster_whisper_transcribe_temp_file_reopenable_and_removed(cached_model):
    """The temp file must be closed before the model reads it, and gone after.

    On Windows, an open NamedTemporaryFile holds an exclusive handle, so
    PyAV's reopen of the path inside model.transcribe() fails with EACCES
    unless the file is closed first. Opening the path inside the mocked
    transcribe reproduces that failure mode on Windows.
    """
    import os

    mock_info = MagicMock()
    mock_info.language = "en"
    mock_info.language_probability = 0.95
    mock_info.duration = 1.5

    seen = {}

    def fake_transcribe(path, **kwargs):
        seen["path"] = path
        with open(path, "rb") as fh:
            seen["content"] = fh.read()
        return iter(()), mock_info

    mock_model = MagicMock()
    mock_model.transcribe.side_effect = fake_transcribe

    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        return_value=mock_model,
    ):
        backend = FasterWhisperBackend(model_size="base", device="cpu")
        backend.transcribe(b"fake audio bytes")

    assert seen["content"] == b"fake audio bytes"
    assert not os.path.exists(seen["path"])


def test_faster_whisper_transcribe_removes_temp_file_on_error(cached_model):
    """The temp file is cleaned up even when transcription fails."""
    import os

    seen = {}

    def fake_transcribe(path, **kwargs):
        seen["path"] = path
        raise RuntimeError("decode failed")

    mock_model = MagicMock()
    mock_model.transcribe.side_effect = fake_transcribe

    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        return_value=mock_model,
    ):
        backend = FasterWhisperBackend(model_size="base", device="cpu")
        with pytest.raises(RuntimeError, match="decode failed"):
            backend.transcribe(b"fake audio bytes")

    assert "path" in seen
    assert not os.path.exists(seen["path"])
    assert "decode failed" in (backend.last_error() or "")


def test_faster_whisper_falls_back_from_unsupported_float16(cached_model):
    mock_model = MagicMock()

    with (
        patch(
            "ultron.speech.faster_whisper.WhisperModel",
            return_value=mock_model,
        ) as mock_whisper,
        patch(
            "ultron.speech.faster_whisper.ctranslate2",
            MagicMock(
                get_supported_compute_types=MagicMock(return_value={"float32", "int8"})
            ),
        ),
    ):
        backend = FasterWhisperBackend(
            model_size="base",
            device="cpu",
            compute_type="float16",
        )
        assert backend._ensure_model() is mock_model

    cached_model.assert_called_once_with("base", local_files_only=True)
    mock_whisper.assert_called_once_with(
        cached_model.return_value,
        device="cpu",
        compute_type="int8",
        local_files_only=True,
    )


def test_faster_whisper_missing_dependency_hint_uses_desktop_extra():
    with patch("ultron.speech.faster_whisper.WhisperModel", new=None):
        backend = FasterWhisperBackend()

        with pytest.raises(ImportError) as excinfo:
            backend._ensure_model()

    assert "uv sync --extra desktop" in str(excinfo.value)
    assert "uv sync --extra speech" not in str(excinfo.value)


def test_faster_whisper_health_no_model():
    """Health returns False before model is loaded."""
    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        new=None,
    ):
        backend = FasterWhisperBackend()
        assert backend.health() is False
        assert "uv sync --extra desktop" in (backend.last_error() or "")


def test_faster_whisper_health_captures_load_error(cached_model):
    with patch(
        "ultron.speech.faster_whisper.WhisperModel",
        side_effect=RuntimeError("missing cublas64_12.dll"),
    ):
        backend = FasterWhisperBackend()
        assert backend.health() is False
        assert "missing cublas64_12.dll" in (backend.last_error() or "")


def test_faster_whisper_supported_formats():
    """Backend supports standard audio formats."""
    with patch("ultron.speech.faster_whisper.WhisperModel"):
        from ultron.speech.faster_whisper import FasterWhisperBackend

        backend = FasterWhisperBackend.__new__(FasterWhisperBackend)
        formats = backend.supported_formats()
        assert "wav" in formats
        assert "mp3" in formats
        assert "webm" in formats


@pytest.fixture
def cached_model(tmp_path):
    directory = tmp_path / "snapshot"
    directory.mkdir()
    for name in ("model.bin", "tokenizer.json", "config.json"):
        (directory / name).write_bytes(b"fixture")
    lookup = MagicMock(return_value=str(directory))
    with patch.dict(
        "sys.modules", {"faster_whisper.utils": SimpleNamespace(download_model=lookup)}
    ):
        yield lookup


@pytest.mark.parametrize("name", ["model.bin", "tokenizer.json", "config.json"])
@pytest.mark.parametrize("empty", [True, False])
def test_incomplete_snapshot_stops_before_model_load_and_retries(
    cached_model, name, empty
):
    asset = Path(cached_model.return_value) / name
    if empty:
        asset.write_bytes(b"")
    else:
        asset.unlink()
    backend = FasterWhisperBackend()
    with patch("ultron.speech.faster_whisper.WhisperModel") as load:
        assert not backend.health()
        assert "incomplete" in backend.last_error()
        load.assert_not_called()
        asset.write_bytes(b"restored")
        assert backend.health()
        assert backend.last_error() is None
        load.assert_called_once()


def test_cache_miss_is_private_and_does_not_retry_online(cached_model, caplog):
    cached_model.side_effect = OSError("private cache path")
    backend = FasterWhisperBackend()
    with patch("ultron.speech.faster_whisper.WhisperModel") as load:
        with pytest.raises(FileNotFoundError, match="not cached"):
            backend.transcribe(b"audio")
        load.assert_not_called()
    cached_model.assert_called_once_with("base", local_files_only=True)
    assert "private cache path" not in backend.last_error()
    assert "private cache path" not in caplog.text


def test_local_directory_bypasses_hub_lookup(cached_model):
    backend = FasterWhisperBackend(model_size=cached_model.return_value)
    with patch("ultron.speech.faster_whisper.WhisperModel") as load:
        assert backend.health()
        assert backend.health()
        cached_model.assert_not_called()
        load.assert_called_once()
        assert load.call_args.args == (cached_model.return_value,)
        assert load.call_args.kwargs["local_files_only"] is True


@pytest.mark.parametrize(
    "path", [r"\\host\share", "//host/share", "https://host/model"]
)
def test_network_paths_are_rejected_before_lookup(cached_model, path):
    with patch("ultron.speech.faster_whisper.WhisperModel") as load:
        assert not FasterWhisperBackend(model_size=path).health()
        cached_model.assert_not_called()
        load.assert_not_called()


def test_missing_cuda_libraries_fall_back_to_the_processor(cached_model):
    """An NVIDIA PC without the CUDA files must still understand speech."""
    broken = MagicMock()
    broken.transcribe.side_effect = RuntimeError(
        "Library cublas64_12.dll is not found or cannot be loaded"
    )
    working = MagicMock()
    working.transcribe.return_value = (
        [SimpleNamespace(text=" hey kim", start=0.0, end=1.0)],
        SimpleNamespace(language="en", language_probability=0.9, duration=1.0),
    )
    with patch(
        "ultron.speech.faster_whisper.WhisperModel", side_effect=[broken, working]
    ) as model:
        backend = FasterWhisperBackend(model_size="base", device="auto")
        assert backend.transcribe(b"audio").text == "hey kim"
    assert model.call_args_list[-1].kwargs["device"] == "cpu"
