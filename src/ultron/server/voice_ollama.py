"""Stream verified on-device Ollama chat without provider fallback."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx

from ultron.server.voice_diagnostics import local_endpoint

_inference = threading.Lock()


class ModelBusy(ValueError):
    """A competing local request already owns the current inference slot."""


@contextmanager
def reserve_model() -> Iterator[None]:
    """Refuse contention instead of queuing a capture or a stale voice action."""
    if not _inference.acquire(blocking=False):
        raise ModelBusy
    try:
        yield
    finally:
        _inference.release()


class LocalModelRequired(ValueError):
    """The selected model cannot be verified as local."""


def stream(
    messages: list[dict[str, Any]],
    url: str,
    model: str,
    cancelled: threading.Event,
) -> Iterator[str]:
    if not local_endpoint(url) or not model or "cloud" in model.casefold():
        raise LocalModelRequired
    if cancelled.is_set():
        return
    with (
        reserve_model(),
        httpx.Client(trust_env=False, follow_redirects=False) as client,
    ):
        info = client.post(f"{url}/api/show", json={"model": model}, timeout=5)
        info.raise_for_status()
        metadata = info.json()
        if (
            not isinstance(metadata, dict)
            or metadata.get("remote_model")
            or metadata.get("remote_host")
            or not isinstance(metadata.get("capabilities"), list)
            or "completion" not in metadata["capabilities"]
        ):
            raise LocalModelRequired
        if cancelled.is_set():
            return
        payload = {
            "model": model,
            "messages": [
                {"role": m["role"], "content": m["content"]}
                for m in messages
                if m.get("role") in ("system", "user", "assistant")
                and isinstance(m.get("content"), str)
            ],
            "stream": True,
            "options": {"num_predict": 700},
        }
        if "thinking" in metadata["capabilities"]:
            payload["think"] = False
        with client.stream(
            "POST", f"{url}/api/chat", json=payload, timeout=120
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if cancelled.is_set():
                    return
                if not line.strip():
                    continue
                chunk = json.loads(line)
                if not isinstance(chunk, dict) or "error" in chunk:
                    raise ValueError("Invalid Ollama response")
                message = chunk.get("message", {})
                if not isinstance(message, dict) or message.get("tool_calls"):
                    raise ValueError("Unexpected response type")
                delta = message.get("content", "")
                if not isinstance(delta, str):
                    raise ValueError("Invalid text")
                if delta:
                    yield delta.replace("\x1e", " ")
                if chunk.get("done") is True:
                    return
            raise ValueError("Incomplete Ollama stream")
