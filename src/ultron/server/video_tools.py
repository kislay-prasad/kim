"""Local trimming and sidecar subtitles for a user-confirmed personal video."""

from __future__ import annotations

import io
import math
import os
import re
import threading
from fractions import Fraction
from typing import Any

import av
import numpy as np

from ultron.server import audio_studio
from ultron.server import voice_files as files

_GUARD = re.compile(
    r"(?:trim|subtitle|caption|(?:add|create) subtitles (?:to|for)) "
    r"(?:my )?(?:video|file)\b",
    re.I,
)
_SUBTITLE = re.compile(
    r"(?:subtitle|caption|(?:add|create) subtitles (?:to|for)) "
    r"(?:my )?(?:video )?file " + files._NUMBER,
    re.I,
)
_TIME = r"([0-9]{1,3}|zero|" + "|".join(files._WORDS) + ")"
_TRIM = re.compile(
    r"trim (?:my )?(?:video )?file "
    + files._NUMBER
    + " from "
    + _TIME
    + " to "
    + _TIME
    + " seconds?",
    re.I,
)
_MAX_SECONDS = 600
_RATE = 16000


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def preview(session: str, text: str) -> str | dict[str, Any]:
    trim = _TRIM.fullmatch(text)
    match = trim or _SUBTITLE.fullmatch(text)
    if not match:
        return "Try subtitle file one or trim video file one from 1 to 3 seconds."
    entry = files.lookup(session, files._number(match[1]))
    if (
        not entry
        or entry.path.suffix.lower() != ".mp4"
        or entry.version[2] > 512 * 1024**2
    ):
        return "Choose a local personal MP4 up to 512 MiB from your last search."
    if audio_studio._RESTRICTED.search(entry.label):
        return "Meeting and call transcription are off."
    interval = None
    if trim:
        start, end = (
            0 if value.lower() == "zero" else files._number(value)
            for value in trim.groups()[1:]
        )
        if not (start < end <= _MAX_SECONDS and end - start <= 60):
            return "Choose up to 60 seconds within the first ten minutes."
        interval = start, end
        target = entry.path.with_name(f"{entry.path.stem} {start}-{end}.mp4")
        operation = (
            f"Copy seconds {start} to {end} of {entry.label} "
            "with re-encoded video and mono audio "
            f"to {target.name}"
        )
    else:
        target = entry.path.with_suffix(".srt")
        operation = f"Use local Whisper on {entry.label} and write {target.name}"
    parent = files._parent_id(target)
    if not parent or os.path.lexists(target):
        return "Output destination unavailable. Nothing overwritten."
    return {
        "confirm": (
            f"{operation} "
            "beside it? Confirm only for your own solo recording. Say yes or cancel."
        ),
        "action": "local_files",
        "args": {
            "entry": entry,
            "video": target,
            "interval": interval,
            "parent": parent,
        },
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


def _clip(
    entry: files.File,
    interval: tuple[int, int],
    samples: np.ndarray,
    stop: threading.Event,
) -> bytes:
    start, end = interval
    if not (0 <= start < end <= len(samples) / _RATE and end - start <= 60):
        raise ValueError
    buffer = io.BytesIO()
    with entry.path.open("rb") as handle:
        info = os.fstat(handle.fileno())
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != entry.version:
            raise ValueError
        with av.open(
            handle, mode="r", format="mov", options={"enable_drefs": "0"}
        ) as movie:
            source = movie.streams.video[0]
            fps = source.average_rate
            if not fps or fps.denominator != 1 or not 1 <= fps <= 60:
                raise ValueError
            rate = int(fps)
            size = source.width, source.height
            if (
                max(size) > 1920
                or min(size) > 1080
                or any(n < 2 or n % 2 for n in size)
            ):
                raise ValueError
            origin = (movie.start_time or 0) / av.time_base
            with av.open(buffer, "w", format="mp4") as out:
                video = out.add_stream("mpeg4", rate=rate)
                video.width, video.height = size
                video.pix_fmt = "yuv420p"
                video.bit_rate = 3_000_000
                audio = out.add_stream("aac", rate=_RATE)
                audio.layout = "mono"
                count = 0
                for n, frame in enumerate(movie.decode(source)):
                    if stop.is_set():
                        raise InterruptedError
                    if (
                        frame.time is None
                        or abs(frame.time - origin - n / rate) > 0.001
                        or (frame.width, frame.height) != size
                        or frame.rotation
                    ):
                        raise ValueError
                    if n < start * rate:
                        continue
                    picture = frame.reformat(format="yuv420p")
                    picture.pts = count
                    picture.time_base = Fraction(1, rate)
                    out.mux(video.encode(picture))
                    lo = count * _RATE // rate
                    count += 1
                    hi = count * _RATE // rate
                    chunk = samples[start * _RATE + lo : start * _RATE + hi]
                    sound = av.AudioFrame.from_ndarray(
                        chunk[None, :], format="flt", layout="mono"
                    )
                    sound.sample_rate = _RATE
                    sound.pts = lo
                    sound.time_base = Fraction(1, _RATE)
                    out.mux(audio.encode(sound))
                    if buffer.tell() > 64 * 1024**2:
                        raise ValueError
                    if count == (end - start) * rate:
                        break
                if count != (end - start) * rate:
                    raise ValueError
                out.mux(video.encode())
                out.mux(audio.encode())
    return buffer.getvalue()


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
        if args.get("interval"):
            payload = _clip(entry, args["interval"], samples, stop)
        else:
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
            return "Could not verify output. Check the output file."
        if args.get("interval"):
            return f"Saved {target.name} beside the original. Review the clip."
        return f"Saved {target.name} beside the video. Review timing and wording."
    except InterruptedError:
        return "Stopped. Nothing written."
    except FileExistsError:
        return "Output destination occupied. Nothing overwritten."
    except (
        ImportError,
        RuntimeError,
        ValueError,
        OSError,
        OverflowError,
        av.error.FFmpegError,
    ):
        if args.get("interval"):
            return (
                "Could not finish trim. Check the interval and use an unrotated MP4 "
                "up to ten minutes, 1080p, whole fps up to 60 and one audio track."
            )
        return (
            "Could not finish subtitles. Check local Whisper and use an MP4 "
            "with one audio track, up to ten minutes."
        )
    finally:
        audio_studio._BUSY.release()
