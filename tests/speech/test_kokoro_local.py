"""Exercise local asset resolution without installing a speech model."""

import socket
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ultron.speech.kokoro_tts import KokoroTTSBackend


@pytest.fixture
def local(monkeypatch, tmp_path):
    files = {}
    for filename in (
        "config.json",
        "kokoro-v1_0.pth",
        "voices/af_heart.pt",
        "voices/bm_george.pt",
    ):
        path = tmp_path / filename
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"fixture")
        files[filename] = str(path)

    def lookup(repo_id, filename):
        assert repo_id == "hexgrad/Kokoro-82M"
        return files.get(filename)

    model = Mock()
    pipeline = Mock()
    pipeline.return_value.voices = {}
    pipeline.return_value.return_value = iter(())
    package = Mock(return_value=True)
    for name, module in {
        "huggingface_hub": SimpleNamespace(try_to_load_from_cache=lookup),
        "kokoro": SimpleNamespace(KModel=model, KPipeline=pipeline),
        "spacy": SimpleNamespace(util=SimpleNamespace(is_package=package)),
        "soundfile": SimpleNamespace(),
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    network = Mock(side_effect=AssertionError("Unexpected network operation"))
    monkeypatch.setattr(socket, "getaddrinfo", network)
    monkeypatch.setattr(socket.socket, "connect", network)
    yield SimpleNamespace(files=files, model=model, pipeline=pipeline, package=package)
    network.assert_not_called()


@pytest.mark.parametrize("asset", ["config.json", "kokoro-v1_0.pth"])
@pytest.mark.parametrize("bad", [None, object(), "missing", "empty"])
def test_health_fails_before_model_construction(local, asset, bad, tmp_path):
    if bad == "empty":
        (tmp_path / asset).write_bytes(b"")
    elif bad == "missing":
        local.files[asset] = str(tmp_path / "missing")
    else:
        local.files[asset] = bad
    assert KokoroTTSBackend(device="cpu").health() is False
    local.model.assert_not_called()


def test_missing_english_model_never_starts_pipeline(local):
    local.package.return_value = False
    with pytest.raises(RuntimeError, match="en_core_web_sm"):
        KokoroTTSBackend(device="cpu").synthesize("test")
    local.package.assert_called_once_with("en_core_web_sm")
    local.pipeline.assert_not_called()


@pytest.mark.parametrize(
    "voice",
    ["../af_heart", "af_heart.pt", "af_heart,/tmp/x", "af_heart,", "af_unknown"],
)
def test_invalid_or_uncached_voice_stops_before_pipeline(local, voice):
    with pytest.raises(RuntimeError, match="voice"):
        KokoroTTSBackend(device="cpu").synthesize("test", voice_id=voice)
    local.pipeline.assert_not_called()


def test_blend_uses_local_packs_and_explicit_model_files(local):
    backend = KokoroTTSBackend(device="cpu")
    voice = "af_heart,bm_george"
    assert backend.synthesize("hello", voice_id=voice).voice_id == voice
    local.model.assert_called_once_with(
        repo_id="hexgrad/Kokoro-82M",
        config=local.files["config.json"],
        model=local.files["kokoro-v1_0.pth"],
    )
    pipeline = local.pipeline.return_value
    assert set(pipeline.voices) == {"af_heart", "bm_george"}
    assert [c.args[0] for c in pipeline.load_single_voice.call_args_list] == [
        local.files[f"voices/{name}.pt"] for name in voice.split(",")
    ]
    pipeline.assert_called_once_with("hello", voice=voice, speed=1.0)
