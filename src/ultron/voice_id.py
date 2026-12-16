"""Voice identification: Ultron answers only its owner's voice.

On first start (or "learn my voice") the owner talks three times; Ultron keeps
a voiceprint (the average speaker embedding) in ~/.openjarvis/voiceid/. After that
every utterance is compared with it, and other voices (its own echo, the TV,
other people) are ignored.

Model: WeSpeaker ResNet34 trained on VoxCeleb (CC BY 4.0), run with onnxruntime.
Input is 80-band Kaldi-style log-mel filterbanks, computed here with numpy.
Before enrollment the feature is off. Once enrolled, missing models deny a match.
"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

from ultron.core.paths import get_config_dir

log = logging.getLogger("ultron.voice_id")
DIR = get_config_dir() / "voiceid"
MODEL = DIR / "voxceleb_resnet34_LM.onnx"
PRINT = DIR / "owner.npy"
# Owner scored 0.36-0.54 live (enrolled in the window, heard by the desktop mic);
# other voices ~0.1. ponytail: one global threshold; tune with ULTRON_VOICE_ID.
THRESHOLD = float(os.environ.get("ULTRON_VOICE_ID", "0.3"))
MIN_SECONDS = 0.8
SR = 16000
# Read-aloud lines for learning a voice, like phone assistants use.
LINES = [
    "Ultron, what's the weather like today?",
    "Ultron, open my email and read the latest message.",
    "Ultron, set a timer for ten minutes and remind me to stretch.",
]


@lru_cache(maxsize=1)
def _mel_bank() -> np.ndarray:
    """Kaldi's 80 triangular mel filters over 256 FFT bins (20 Hz to 8 kHz)."""

    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f) / 700.0)

    edges = np.linspace(mel(20.0), mel(SR / 2), 82)
    bins = mel(np.arange(256) * SR / 512)
    lo, mid, hi = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    up = (bins - lo) / (mid - lo)
    down = (hi - bins) / (hi - mid)
    return np.maximum(0.0, np.minimum(up, down))  # (80, 256)


def fbank(audio: np.ndarray) -> np.ndarray:
    """(frames, 80) log-mel features, mean-normalized, like Kaldi/WeSpeaker."""
    x = audio.astype(np.float64) * 32768.0
    n = 1 + (len(x) - 400) // 160
    frames = x[np.arange(400)[None, :] + 160 * np.arange(n)[:, None]]
    frames -= frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1].copy()
    frames[:, 0] *= 0.03
    window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85
    power = np.abs(np.fft.rfft(frames * window, 512)) ** 2
    feats = np.log(np.maximum(power[:, :256] @ _mel_bank().T, 1.19e-7))
    return (feats - feats.mean(axis=0)).astype(np.float32)


URL = (
    "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM"
    "/resolve/main/voxceleb_resnet34_LM.onnx"
)
SHA256 = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"


def ensure_model() -> bool:
    """Download the 26 MB model once (fixed URL, hash-checked). True if present."""
    if MODEL.exists():
        return True
    import hashlib

    import httpx

    try:
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = MODEL.with_suffix(".part")
        r = httpx.get(URL, follow_redirects=True, timeout=120)
        r.raise_for_status()
        tmp.write_bytes(r.content)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != SHA256:
            tmp.unlink()
            log.warning("Voice model download didn't match its checksum")
            return False
        tmp.replace(MODEL)
        return True
    except Exception as exc:
        log.warning("Voice model download failed: %s", exc)
        return False


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort

    return ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])


def embed(audio: np.ndarray) -> np.ndarray:
    """Unit-length 256-number voiceprint of one clip (16 kHz float audio)."""
    out = _session().run(None, {"feats": fbank(audio)[None]})[0][0]
    return out / np.linalg.norm(out)


_voice_lock = threading.RLock()


def revision() -> tuple[int, int, int] | None:
    """Detect replacement by the server even when the tray runs separately."""
    try:
        info = PRINT.stat()
    except FileNotFoundError:
        return None
    return info.st_ino, info.st_mtime_ns, info.st_size


def enroll(clips: list[np.ndarray]) -> None:
    """Publish a complete voiceprint atomically, keeping the old one on failure."""
    mean = np.mean([embed(c) for c in clips], axis=0)
    norm = np.linalg.norm(mean)
    if not np.isfinite(norm) or not norm:
        raise ValueError("Could not identify a speaker")
    PRINT.parent.mkdir(parents=True, exist_ok=True)
    with _voice_lock:
        temp = tempfile.NamedTemporaryFile(dir=PRINT.parent, delete=False)
        path = Path(temp.name)
        try:
            with temp:
                np.save(temp, mean / norm)
            path.replace(PRINT)
            _owner.cache_clear()
        finally:
            path.unlink(missing_ok=True)


def forget(expected: tuple[int, int, int]) -> bool:
    """Apply the approved reset only to the reviewed enrollment."""
    with _voice_lock:
        if expected is None or revision() != expected:
            return False
        PRINT.unlink()
        _owner.cache_clear()
        return True


@lru_cache(maxsize=1)
def _owner(version: tuple[int, int, int] | None) -> np.ndarray | None:
    return np.load(PRINT, allow_pickle=False) if version is not None else None


def active() -> bool:
    return MODEL.exists() and _owner(revision()) is not None


def score(audio: np.ndarray) -> float | None:
    """Similarity to the owner (about -1..1), or None when it can't be judged."""
    if not active() or len(audio) < MIN_SECONDS * SR:
        return None
    owner = _owner(revision())
    return None if owner is None else float(embed(audio) @ owner)


def is_owner(audio: np.ndarray) -> bool:
    """An enrolled voice requires a positive match, including on short phrases."""
    if not PRINT.exists():
        return True
    try:
        result = score(audio)
    except Exception as exc:
        log.warning("Voice check failed (%s)", type(exc).__name__)
        return False
    return result is not None and result >= THRESHOLD
