"""Stream verified on-device Ollama chat without provider fallback."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import psutil

from ultron.server.voice_diagnostics import local_endpoint

_inference = threading.Lock()
# Initial floor for the 16 GiB laptop, pending device measurements. This is
# available system RAM, not a forecast of model size or free GPU memory.
_MIN_AVAILABLE = 2 * 1024**3


class MemoryPressure(ValueError):
    """The local service cannot safely begin another inference."""


def _available_ram() -> int:
    return psutil.virtual_memory().available


def _check_ram() -> None:
    try:
        available = _available_ram()
        if type(available) is not int or available < 0:
            raise ValueError
    except (psutil.Error, OSError, ValueError, NotImplementedError):
        raise MemoryPressure(
            "I couldn't check available RAM. Check Task Manager and try again."
        ) from None
    if available < _MIN_AVAILABLE:
        raise MemoryPressure(
            "Less than 2 GiB of RAM is available. Free some memory and ask again."
        )


class ModelBusy(ValueError):
    """A competing local request already owns the current inference slot."""


@contextmanager
def reserve_model() -> Iterator[None]:
    """Refuse contention instead of queuing a capture or a stale voice action."""
    if not _inference.acquire(blocking=False):
        raise ModelBusy
    try:
        _check_ram()
        yield
    finally:
        _inference.release()


class LocalModelRequired(ValueError):
    """The selected model cannot be verified as local."""


class LocalServiceUnavailable(httpx.ConnectError):
    """Ollama refused the local metadata check before receiving any prompt."""


class LocalServiceStarting(httpx.HTTPError):
    """The metadata endpoint returned 503 before any prompt was submitted."""


def _refused(error: httpx.ConnectError) -> bool:
    # HTTPX and httpcore wrap socket errors. Avoid matching localized messages.
    cause: BaseException | None = error
    for _ in range(4):
        if isinstance(cause, ConnectionRefusedError):
            return True
        if cause is None:
            break
        cause = cause.__cause__ or cause.__context__
    return False


def _probe(
    client: httpx.Client, url: str, model: str, cancelled: threading.Event
) -> httpx.Response | None:
    """Allow a brief local restart. Only the model name may be sent again."""
    delays = (0.0, 0.25, 0.75)
    for attempt, delay in enumerate(delays, 1):
        if cancelled.wait(delay):
            return None
        try:
            info = client.post(f"{url}/api/show", json={"model": model}, timeout=5)
            if info.status_code != 503:
                return info
            # Never shorten a requested delay or hold the slot for a long wait.
            # Even the longest scheduled pause is less than one second.
            if attempt == len(delays) or info.headers.get("Retry-After") not in (
                None,
                "0",
            ):
                raise LocalServiceStarting("Local metadata unavailable")
        except httpx.ConnectError as exc:
            if not _refused(exc):
                raise
    raise LocalServiceUnavailable("Local Ollama unavailable")


def supports_local(metadata: Any, capability: str) -> bool:
    """Require an unambiguous local /api/show response before using private data."""
    if not isinstance(metadata, dict):
        return False
    # A remote field with an empty or malformed value cannot establish locality.
    if "remote_model" in metadata or "remote_host" in metadata:
        return False
    capabilities = metadata.get("capabilities")
    return (
        isinstance(capabilities, list)
        and all(isinstance(item, str) and item.strip() for item in capabilities)
        and capability in capabilities
    )


def _require_chat(metadata: Any) -> None:
    if not supports_local(metadata, "completion"):
        raise LocalModelRequired


def diagnose(url: str, model: str) -> str:
    """Check the configured model without a prompt, inference or fallback."""
    if not local_endpoint(url):
        return "Use a loopback address for Ollama."
    unavailable = "Select an on-device Ollama model that supports chat."
    if not model or "cloud" in model.casefold():
        return unavailable
    if _inference.locked():
        return "The local model is busy. Check again after the current task."
    try:
        _check_ram()
        with httpx.Client(trust_env=False, follow_redirects=False) as client:
            info = client.post(f"{url}/api/show", json={"model": model}, timeout=2)
        if info.status_code == 404:
            return "Install the selected model in Ollama or choose an installed model."
        info.raise_for_status()
        _require_chat(info.json())
    except LocalModelRequired:
        return unavailable
    except MemoryPressure as exc:
        return str(exc)
    except httpx.ConnectError:
        return "Start Ollama on this computer, then say check my local chat model."
    except (httpx.HTTPError, ValueError):
        return (
            "Ollama did not return usable model details. Check the service and retry."
        )
    return "The selected model supports local chat. Response generation was not tested."


def stream(
    messages: Iterable[dict[str, Any]],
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
        info = _probe(client, url, model, cancelled)
        if info is None:
            return
        info.raise_for_status()
        metadata = info.json()
        _require_chat(metadata)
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
        # A lazy private source can be interrupted during extraction.
        if cancelled.is_set():
            return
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
