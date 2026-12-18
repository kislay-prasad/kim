"""Validate local Whisper assets before starting desktop audio workloads."""

from pathlib import Path


def _local_path(value: str) -> Path:
    if value.replace("\\", "/").startswith("//") or "://" in value:
        raise ValueError("Whisper requires a local model.")
    return Path(value)


def cached_whisper(model: str, *, allow_directory: bool = False) -> str:
    """Use the model cache unless the user configured a specific directory."""
    from faster_whisper.utils import download_model

    directory = _local_path(model)
    if not (allow_directory and directory.is_dir()):
        directory = _local_path(download_model(model, local_files_only=True))

    # With no tokenizer, Faster-Whisper can fetch a replacement separately
    # even when the model constructor receives local_files_only=True.
    for name in ("tokenizer.json", "model.bin", "config.json"):
        asset = directory / name
        if not asset.is_file() or not asset.stat().st_size:
            raise FileNotFoundError("Local Whisper model is incomplete.")
    return str(directory)
