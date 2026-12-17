"""Offline processing of an approved personal PCM recording. No live capture."""

from __future__ import annotations

import io
import os
import re
import threading
import wave
from pathlib import Path
from typing import Any

import numpy as np

from ultron.server import voice_files as files

_GUARD = re.compile(
    r"(?:clean(?: up)?|transcribe) (?:my |personal )?(?:audio|recording|wav|file)\b",
    re.I,
)
_COMMAND = re.compile(
    r"(clean(?: up)?|transcribe) (?:my |personal )?(?:(?:audio|recording|wav) )?file "
    + files._NUMBER,
    re.I,
)
_RESTRICTED = re.compile(r"(?:meeting|conference|call|teams|zoom|interview)", re.I)
_LIMIT = 64 * 1024**2
_BUSY = threading.Lock()


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def preview(session: str, text: str) -> str | dict[str, Any]:
    match = _COMMAND.fullmatch(text)
    if not match:
        return "Try clean audio file one or transcribe audio file one."
    entry = files.lookup(session, files._number(match[2]))
    if not entry or entry.path.suffix.lower() != ".wav" or entry.version[2] > _LIMIT:
        return "Choose a local personal WAV up to 64 MiB from your last search."
    if _RESTRICTED.search(entry.label):
        return "Meeting and call transcription are off."
    transcribe = match[1].casefold() == "transcribe"
    docs = files._folder("Documents")
    if docs is None:
        return "Local Documents unavailable."
    target = docs / (
        entry.path.stem + (" transcript.txt" if transcribe else " cleaned.wav")
    )
    parent = files._parent_id(target)
    if not parent or os.path.lexists(target):
        return "Destination unavailable. Nothing overwritten."
    verb = "Transcribe locally with Whisper" if transcribe else "Reduce noise locally"
    return {
        "confirm": (
            f"{verb} on {entry.label} and save Documents/{target.name}? "
            "Confirm only for your own solo recording. Say yes or cancel."
        ),
        "action": "local_files",
        "args": {
            "entry": entry,
            "audio": target,
            "parent": parent,
            "transcribe": transcribe,
        },
    }


def _read(entry: files.File) -> tuple[np.ndarray, int]:
    with entry.path.open("rb") as handle:
        info = os.fstat(handle.fileno())
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != entry.version:
            raise ValueError
        with wave.open(handle, "rb") as wav:
            rate, channels, count = (
                wav.getframerate(),
                wav.getnchannels(),
                wav.getnframes(),
            )
            if (
                channels not in (1, 2)
                or wav.getsampwidth() != 2
                or not 8000 <= rate <= 48000
                or not 1 <= count <= 600 * rate
                or count * 2 * channels > _LIMIT
            ):
                raise ValueError
            raw = wav.readframes(count)
    if len(raw) != count * channels * 2 or files.inspect_file(entry.path) != entry:
        raise ValueError
    pcm = np.frombuffer(raw, dtype="<i2").reshape(-1, channels)
    return pcm.mean(axis=1, dtype=np.float32) / 32768.0, rate


def clean(samples: np.ndarray, rate: int, stop: threading.Event) -> np.ndarray:
    """Attenuate low rumble and steady background noise with overlap-add FFTs."""
    size = 512 if rate <= 24000 else 1024
    hop = size // 2
    window = np.sqrt(np.hanning(size + 1)[:-1]).astype(np.float32)
    padded = np.pad(samples, (hop, size))
    frames = np.lib.stride_tricks.sliding_window_view(padded, size)[::hop]
    output = np.zeros_like(padded)
    freq = np.fft.rfftfreq(size, 1 / rate)
    highpass = np.clip((freq - 55) / 85, 0, 1)
    for start in range(0, len(frames), 128):
        if stop.is_set():
            raise InterruptedError
        fft = np.fft.rfft(frames[start : start + 128] * window)
        power = np.abs(fft) ** 2
        noise = np.percentile(power, 15, axis=0)
        # Cap the floor in tonal bins so sustained speech is not treated as noise.
        floor = np.minimum(noise, 3 * np.median(noise))
        gain = np.sqrt(np.clip(1 - 2 * floor / (power + 1e-10), 0.12, 1))
        block = np.fft.irfft(fft * gain * highpass, n=size) * window
        for i, frame in enumerate(block, start):
            output[i * hop : i * hop + size] += frame
    return np.clip(output[hop : hop + len(samples)], -1, 1)


def _encode(samples: np.ndarray, rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setframerate(rate)
        wav.setsampwidth(2)
        wav.writeframes(np.rint(samples * 32767).astype("<i2").tobytes())
    return buffer.getvalue()


def _model() -> Any:
    from faster_whisper import WhisperModel
    from faster_whisper.utils import download_model

    directory = Path(download_model("base", local_files_only=True))
    if not all(
        (directory / name).is_file()
        for name in ("tokenizer.json", "model.bin", "config.json")
    ):
        raise FileNotFoundError
    return WhisperModel(
        str(directory), device="cpu", compute_type="int8", local_files_only=True
    )


def segments(
    samples: np.ndarray, stop: threading.Event
) -> list[tuple[float, float, str]]:
    if stop.is_set():
        raise InterruptedError
    model = _model()
    parts, _ = model.transcribe(samples, beam_size=3, vad_filter=True)
    result = []
    for part in parts:
        if stop.is_set():
            raise InterruptedError
        text = part.text.strip()
        if text:
            result.append((part.start, part.end, text))
    return result


def _transcript(data: np.ndarray, rate: int, stop: threading.Event) -> bytes:
    if rate != 16000:
        from faster_whisper.audio import decode_audio

        data = decode_audio(io.BytesIO(_encode(data, rate)))
    return "\n".join(text for _, _, text in segments(data, stop)).encode("utf-8")


def execute(args: dict[str, Any]) -> str:
    entry, target, stop = args["entry"], args["audio"], args["stop"]
    if not _BUSY.acquire(blocking=False):
        return "An audio job is running. Please try later."
    try:
        if stop.is_set() or files.inspect_file(entry.path) != entry:
            return "Stopped or source changed. Nothing written."
        try:
            data, rate = _read(entry)
        except (ValueError, wave.Error, EOFError):
            return "Use 16-bit mono or stereo PCM WAV, 8 to 48 kHz, up to ten minutes."
        if args["transcribe"]:
            try:
                payload = _transcript(data, rate, stop)
            except (ImportError, RuntimeError, ValueError, OSError):
                return (
                    "No transcript written. Check the local Whisper base installation."
                )
            if not payload:
                return "No speech detected. Nothing written."
        else:
            payload = _encode(clean(data, rate, stop), rate)
        if (
            stop.is_set()
            or files._parent_id(target) != args["parent"]
            or files.inspect_file(entry.path) != entry
        ):
            return "Stopped or files changed. Nothing written."
        with target.open("xb") as output:
            output.write(payload)
        if not files.inspect_file(target) or target.read_bytes() != payload:
            return "Could not verify output. Check Documents."
        return f"Saved Documents/{target.name}. Review it for accuracy."
    except (OSError, ValueError):
        return "Could not finish. Check Documents. Nothing overwritten."
    finally:
        _BUSY.release()
