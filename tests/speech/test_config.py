"""Tests for speech configuration."""

from kim.core.config import KimConfig, SpeechConfig


def test_speech_config_defaults():
    cfg = SpeechConfig()
    assert cfg.backend == "auto"
    assert cfg.model == "base"
    assert cfg.language == ""
    assert cfg.device == "auto"
    assert cfg.compute_type == "float16"


def test_kim_config_has_speech():
    cfg = KimConfig()
    assert hasattr(cfg, "speech")
    assert isinstance(cfg.speech, SpeechConfig)
    assert cfg.speech.backend == "auto"


def test_kim_system_has_speech_backend():
    """KimSystem has a speech_backend attribute."""
    from kim.system import KimSystem

    assert "speech_backend" in KimSystem.__dataclass_fields__
