"""Local sidecar subtitles for a user-confirmed personal video."""

from __future__ import annotations

import math
import os
import re
import threading
from typing import Any

import av
import numpy as np

from ultron.server import audio_studio
from ultron.server import voice_files as files

_GUARD = re.compile(
    r"(?:subtitle|caption|(?:add|create) subtitles (?:to|for)) "
    r"(?:my )?(?:video|file)\b",
    re.I,
)
_SUBTITLE = re.compile(
    r"(?:subtitle|caption|(?:add|create) subtitles (?:to|for)) "
    r"(?:my )?(?:video )?file " + files._NUMBER,
    re.I,
)
_MAX_SECONDS = 600
_RATE = 16000


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def preview(session: str, text: str) -> str | dict[str, Any]:
    match = _SUBTITLE.fullmatch(text)
    if not match:
        return "Try add subtitles to video file one."
    entry = files.lookup(session, files._number(match[1]))
    if (
        not entry
        or entry.path.suffix.lower() != ".mp4"
        or entry.version[2] > 512 * 1024**2
    ):
        return "Choose a local personal MP4 up to 512 MiB from your last search."
    if audio_studio._RESTRICTED.search(entry.label):
        return "Meeting and call transcription are off."
    target = entry.path.with_suffix(".srt")
    parent = files._parent_id(target)
    if not parent or os.path.lexists(target):
        return "Subtitle destination unavailable. Nothing overwritten."
    return {
        "confirm": (
            f"Use local Whisper on {entry.label} and write {target.name} "
            "beside it? Confirm only for your own solo recording. Say yes or cancel."
        ),
        "action": "local_files",
        "args": {"entry": entry, "video": target, "parent": parent},
    }


def _audio(entry: files.File, stop: threading.Event) -> np.ndarray:
    with entry.path.open("rb") as handle:
        info = os.fstat(handle.fileno())
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != entry.version:
            raise ValueError
        with av.open(
            handle, mode="r", format="mov", options={"enable_drefs": "0"}
        ) as movie:
            if len(movie.streams.video) != 1 or len(movie.streams.audio) != 1:
                raise ValueError
            if not movie.duration or movie.duration > _MAX_SECONDS * av.time_base:
                raise ValueError
            stream = movie.streams.audio[0]
            resampler = av.AudioResampler(format="flt", layout="mono", rate=_RATE)
            origin = (movie.start_time or 0) / av.time_base
            samples = np.zeros(
                math.ceil(movie.duration * _RATE / av.time_base), dtype=np.float32
            )
            written = 0

            def append(frame: av.AudioFrame) -> None:
                nonlocal written
                if frame.pts is None or frame.time_base is None:
                    raise ValueError
                offset = round((float(frame.pts * frame.time_base) - origin) * _RATE)
                if offset < -_RATE or offset > len(samples) + _RATE:
                    raise ValueError
                block = frame.to_ndarray().reshape(-1)
                lo = max(0, offset)
                hi = min(len(samples), offset + len(block))
                if hi > lo:
                    samples[lo:hi] = block[lo - offset : hi - offset]
                    written += hi - lo
                if written > len(samples) + _RATE:
                    raise ValueError

            for frame in movie.decode(stream):
                if stop.is_set():
                    raise InterruptedError
                for piece in resampler.resample(frame):
                    append(piece)
            for piece in resampler.resample(None):
                append(piece)
            if not written:
                raise ValueError
            return samples


def _clock(ms: int) -> str:
    minutes, rest = divmod(ms, 60000)
    seconds, millis = divmod(rest, 1000)
    return f"{minutes // 60:02d}:{minutes % 60:02d}:{seconds:02d},{millis:03d}"


def subtitles(parts: list[tuple[float, float, str]], duration: float) -> bytes:
    end = 0
    cues = []
    for start, finish, body in parts:
        text = " ".join(body.split())
        if not text:
            continue
        begin = max(end, round(start * 1000))
        until = min(round(duration * 1000), round(finish * 1000))
        if until <= begin:
            raise ValueError
        cues.append(f"{len(cues) + 1}\n{_clock(begin)} --> {_clock(until)}\n{text}\n")
        end = until
    return "\n".join(cues).encode("utf-8")


def execute(args: dict[str, Any]) -> str:
    entry, target, stop = args["entry"], args["video"], args["stop"]
    if not audio_studio._BUSY.acquire(blocking=False):
        return "Another audio job is running. Try again later."
    try:
        if stop.is_set() or files.inspect_file(entry.path) != entry:
            return "Stopped or source changed."
        samples = _audio(entry, stop)
        if stop.is_set() or files.inspect_file(entry.path) != entry:
            return "Stopped or source changed."
        parts = audio_studio.segments(samples, stop)
        payload = subtitles(parts, len(samples) / _RATE)
        if not payload:
            return "No speech detected. Nothing written."
        if (
            stop.is_set()
            or files._parent_id(target) != args["parent"]
            or files.inspect_file(entry.path) != entry
        ):
            return "Stopped or files changed. Nothing written."
        with target.open("xb") as output:
            output.write(payload)
        if not files.inspect_file(target) or target.read_bytes() != payload:
            return "Could not verify subtitles. Check the output file."
        return f"Saved {target.name} beside the video. Review timing and wording."
    except FileExistsError:
        return "Subtitle destination occupied. Nothing overwritten."
    except (
        ImportError,
        RuntimeError,
        ValueError,
        OSError,
        OverflowError,
        av.error.FFmpegError,
    ):
        return (
            "Could not finish subtitles. Check local Whisper and use an MP4 "
            "with one audio track, up to ten minutes."
        )
    finally:
        audio_studio._BUSY.release()
