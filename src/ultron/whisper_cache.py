"""Validate local Whisper assets before starting desktop audio workloads."""

import os
from pathlib import Path


def _local_path(value: str) -> Path:
    if value.replace("\\", "/").startswith("//") or "://" in value:
        raise ValueError("Whisper requires a local model.")
    return Path(value)


def tray_wake_model() -> str:
    return cached_whisper("tiny.en")


def tray_speech_model() -> str:
    configured = os.environ.get("ULTRON_DESKTOP_STT")
    return cached_whisper(configured or "base.en", allow_directory=bool(configured))


def recording_model() -> str:
    return cached_whisper("base")


def cached_whisper(model: str, *, allow_directory: bool = False) -> str:
    """Use the model cache unless the user configured a specific directory."""
    from faster_whisper.utils import download_model

    directory = _local_path(model)
    try:
        if not (allow_directory and directory.is_dir()):
            directory = _local_path(download_model(model, local_files_only=True))
    except Exception:
        raise FileNotFoundError(
            "Whisper model is not cached. Install it locally before using speech."
        ) from None

    # With no tokenizer, Faster-Whisper can fetch a replacement separately
    # even when the model constructor receives local_files_only=True.
    for name in ("tokenizer.json", "model.bin", "config.json"):
        asset = directory / name
        try:
            if asset.is_file() and asset.stat().st_size:
                continue
        except OSError:
            pass
        raise FileNotFoundError("Local Whisper model is incomplete. Repair the cache.")
    return str(directory)
