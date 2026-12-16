"""Gemini streaming must not block the event loop (KIM Phase 0, step 2).

All tests use fake Gemini clients with deliberate delays; none call the real
Gemini API.
"""

from __future__ import annotations

import asyncio
import sys
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from tests.engine.test_cloud_stream_full import (
    _google_stream_chunk,
    _google_types_modules,
    _make_cloud_engine,
)
from ultron.core.types import Message, Role
from ultron.engine.cloud import _iterate_in_thread

_DELAY = 0.15  # seconds the fake network waits before each chunk


def _slow_chunks(chunks: list[Any]):
    """A blocking iterator, like google-genai's synchronous stream."""
    for chunk in chunks:
        time.sleep(_DELAY)
        yield chunk


async def _count_ticks_while(coro) -> tuple[Any, int]:
    """Run ``coro`` and count how often another task got to run meanwhile."""
    ticks = 0
    done = asyncio.Event()

    async def ticker() -> None:
        nonlocal ticks
        while not done.is_set():
            await asyncio.sleep(0.01)
            ticks += 1

    task = asyncio.create_task(ticker())
    try:
        result = await coro
    finally:
        done.set()
        await task
    return result, ticks


def _patched_genai(monkeypatch: pytest.MonkeyPatch):
    for name, module in _google_types_modules().items():
        monkeypatch.setitem(sys.modules, name, module)


@pytest.mark.asyncio
async def test_stream_full_google_lets_other_tasks_run(monkeypatch):
    _patched_genai(monkeypatch)
    client = MagicMock()
    client.models.generate_content_stream.side_effect = lambda **_: _slow_chunks(
        [_google_stream_chunk(text="Hello"), _google_stream_chunk(text=" world")]
    )
    engine = _make_cloud_engine(google_client=client)
    engine._thought_sigs = {}

    async def collect():
        return [
            c
            async for c in engine.stream_full(
                [Message(role=Role.USER, content="hi")], model="gemini-2.5-flash"
            )
        ]

    chunks, ticks = await _count_ticks_while(collect())
    assert [c.content for c in chunks[:-1]] == ["Hello", " world"]
    assert chunks[-1].finish_reason == "stop"
    # Two chunks at 0.15 s each give the ticker ~30 chances at 10 ms. When the
    # stream blocked the loop, the ticker could not run at all while it waited.
    assert ticks >= 10


@pytest.mark.asyncio
async def test_text_stream_google_lets_other_tasks_run(monkeypatch):
    _patched_genai(monkeypatch)
    client = MagicMock()
    client.models.generate_content_stream.side_effect = lambda **_: _slow_chunks(
        [SimpleNamespace(text="a"), SimpleNamespace(text="b")]
    )
    engine = _make_cloud_engine(google_client=client)

    async def collect():
        return [
            t
            async for t in engine._stream_google(
                [Message(role=Role.USER, content="hi")],
                model="gemini-2.5-flash",
                temperature=0.2,
                max_tokens=50,
            )
        ]

    tokens, ticks = await _count_ticks_while(collect())
    assert tokens == ["a", "b"]
    assert ticks >= 10


@pytest.mark.asyncio
async def test_iterate_in_thread_keeps_order_and_handles_empty():
    assert [x async for x in _iterate_in_thread(lambda: iter([1, 2, 3]))] == [1, 2, 3]
    assert [x async for x in _iterate_in_thread(lambda: iter([]))] == []


@pytest.mark.asyncio
async def test_iterate_in_thread_passes_errors_through():
    def broken():
        yield "first"
        raise RuntimeError("connection reset")

    got = []
    with pytest.raises(RuntimeError, match="connection reset"):
        async for item in _iterate_in_thread(broken):
            got.append(item)
    assert got == ["first"]


@pytest.mark.asyncio
async def test_iterate_in_thread_closes_stream_when_consumer_stops():
    closed = []

    def stream():
        try:
            yield 1
            yield 2
            yield 3
        finally:
            closed.append(True)

    agen = _iterate_in_thread(stream)
    assert await agen.__anext__() == 1
    await agen.aclose()  # e.g. the user barged in and the turn was cancelled
    assert closed == [True]
