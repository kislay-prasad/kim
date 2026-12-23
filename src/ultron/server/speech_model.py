"""Fetch the local speech model once, when the owner's app asks for it.

Speech-to-text only ever loads from the local cache. A fresh installation has
nothing cached, so the server starts without speech; after the download this
switches speech on without a restart.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

logger = logging.getLogger("ultron.speech")

router = APIRouter(prefix="/v1/speech/model", tags=["speech"])

# Only the standard Whisper sizes: never an arbitrary repository.
_SIZES = {"tiny", "tiny.en", "base", "base.en", "small", "small.en", "medium"}
_FAILED = "Could not download the speech model. Check the internet and try again."
_LOCK = threading.Lock()
_JOB: dict[str, Any] = {"thread": None, "error": ""}


def _config():
    from ultron.core.config import load_config

    return load_config()


def _cached(name: str) -> bool:
    from ultron.whisper_cache import cached_whisper

    try:
        cached_whisper(name)
    except (FileNotFoundError, ValueError, ImportError):
        return False
    return True


def _fetch(name: str) -> None:
    from faster_whisper.utils import download_model

    download_model(name)


def _backend(config):
    from ultron.speech._discovery import get_speech_backend

    return get_speech_backend(config)


def _downloading() -> bool:
    return _JOB["thread"] is not None and _JOB["thread"].is_alive()


def _download(app, config) -> None:
    try:
        if not _cached(config.speech.model):
            _fetch(config.speech.model)
        backend = _backend(config)
        if backend is None:
            raise RuntimeError("speech backend did not start")
        app.state.speech_backend = backend
    except Exception as exc:
        # The exception text can hold local paths.
        logger.warning("Speech model setup failed (%s)", type(exc).__name__)
        _JOB["error"] = _FAILED


def _status(app) -> dict[str, Any]:
    return {
        "ready": getattr(app.state, "speech_backend", None) is not None,
        "downloading": _downloading(),
        "error": _JOB["error"],
    }


class _Download(BaseModel):
    # A JSON body forces a CORS preflight, so another website cannot send this.
    confirm: bool


@router.get("")
def model_status(request: Request) -> dict[str, Any]:
    return _status(request.app)


@router.post("")
def download(body: _Download, request: Request) -> dict[str, Any]:
    config = _config()
    if (
        not body.confirm
        or config.speech.backend not in {"auto", "faster-whisper"}
        or config.speech.model not in _SIZES
    ):
        raise HTTPException(status_code=400, detail="Nothing to download.")
    with _LOCK:
        if getattr(request.app.state, "speech_backend", None) is None:
            if not _downloading():
                _JOB["error"] = ""
                _JOB["thread"] = threading.Thread(
                    target=_download, args=(request.app, config), daemon=True
                )
                _JOB["thread"].start()
    return _status(request.app)
