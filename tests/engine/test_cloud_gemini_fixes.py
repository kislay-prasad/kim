"""Regression tests for KIM's Gemini engine fixes (Phase 0, step 1).

All tests here use fake Gemini clients; none call the real Gemini API.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from tests.engine.test_cloud_stream_full import (
    _google_stream_chunk,
    _google_types_modules,
    _make_cloud_engine,
)
from ultron.core.types import Message, Role, ToolCall

_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get weather",
            "parameters": {"type": "object", "properties": {}},
        },
    }
]


def _fc_part(name: str, args: dict[str, Any], sig: bytes | None = None) -> Any:
    return SimpleNamespace(
        function_call=SimpleNamespace(name=name, args=args),
        text=None,
        thought_signature=sig,
    )


def _response(*parts: Any) -> Any:
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=list(parts)))],
        text=None,
        usage_metadata=None,
    )


def _generate(engine: Any, messages: list[Message], monkeypatch, **kw: Any) -> Any:
    with monkeypatch.context() as patch:
        for name, module in _google_types_modules().items():
            patch.setitem(sys.modules, name, module)
        return engine._generate_google(
            messages, model="gemini-2.5-flash", temperature=0.2, max_tokens=100, **kw
        )


async def _stream_full(engine: Any, messages: list[Message], monkeypatch) -> list:
    with monkeypatch.context() as patch:
        for name, module in _google_types_modules().items():
            patch.setitem(sys.modules, name, module)
        return [
            c
            async for c in engine.stream_full(
                messages, model="gemini-2.5-flash", tools=_TOOLS
            )
        ]


# -- every system message reaches Gemini -----------------------------------


def test_generate_keeps_all_system_messages(monkeypatch: pytest.MonkeyPatch):
    client = MagicMock()
    client.models.generate_content.return_value = _response()
    engine = _make_cloud_engine(google_client=client)
    engine._thought_sigs = {}
    messages = [
        Message(role=Role.SYSTEM, content="GUARD: never send without a yes."),
        Message(role=Role.USER, content="hi"),
        Message(role=Role.SYSTEM, content="Live data: 31 C in Chennai."),
    ]
    _generate(engine, messages, monkeypatch)
    config = client.models.generate_content.call_args.kwargs["config"]
    assert "GUARD: never send without a yes." in config.system_instruction
    assert "Live data: 31 C in Chennai." in config.system_instruction
    assert config.system_instruction.index("GUARD") < config.system_instruction.index(
        "Live data"
    )


@pytest.mark.asyncio
async def test_stream_full_keeps_all_system_messages(monkeypatch: pytest.MonkeyPatch):
    client = MagicMock()
    client.models.generate_content_stream.return_value = iter(
        [_google_stream_chunk(text="ok")]
    )
    engine = _make_cloud_engine(google_client=client)
    engine._thought_sigs = {}
    messages = [
        Message(role=Role.SYSTEM, content="first"),
        Message(role=Role.SYSTEM, content="second"),
        Message(role=Role.USER, content="hi"),
    ]
    await _stream_full(engine, messages, monkeypatch)
    config = client.models.generate_content_stream.call_args.kwargs["config"]
    assert config.system_instruction == "first\n\nsecond"


@pytest.mark.asyncio
async def test_text_stream_keeps_all_system_messages(monkeypatch: pytest.MonkeyPatch):
    client = MagicMock()
    client.models.generate_content_stream.return_value = iter(
        [SimpleNamespace(text="ok")]
    )
    engine = _make_cloud_engine(google_client=client)
    messages = [
        Message(role=Role.SYSTEM, content="a"),
        Message(role=Role.SYSTEM, content="b"),
        Message(role=Role.USER, content="hi"),
    ]
    with monkeypatch.context() as patch:
        for name, module in _google_types_modules().items():
            patch.setitem(sys.modules, name, module)
        out = [
            t
            async for t in engine._stream_google(
                messages, model="gemini-2.5-flash", temperature=0.2, max_tokens=50
            )
        ]
    assert out == ["ok"]
    config = client.models.generate_content_stream.call_args.kwargs["config"]
    assert config.system_instruction == "a\n\nb"


# -- non-streamed tool-call ids are unique -----------------------------------


def test_generate_same_tool_twice_gets_distinct_ids(monkeypatch: pytest.MonkeyPatch):
    client = MagicMock()
    client.models.generate_content.return_value = _response(
        _fc_part("get_weather", {"city": "Chennai"}, b"sig-1"),
        _fc_part("get_weather", {"city": "Delhi"}, b"sig-2"),
    )
    engine = _make_cloud_engine(google_client=client)
    engine._thought_sigs = {}
    result = _generate(
        engine, [Message(role=Role.USER, content="w")], monkeypatch, tools=_TOOLS
    )
    ids = [tc["id"] for tc in result["tool_calls"]]
    assert len(set(ids)) == 2
    assert engine._thought_sigs[ids[0]] == b"sig-1"
    assert engine._thought_sigs[ids[1]] == b"sig-2"


def test_generate_ids_differ_across_requests(monkeypatch: pytest.MonkeyPatch):
    client = MagicMock()
    client.models.generate_content.side_effect = [
        _response(_fc_part("get_weather", {}, b"a")),
        _response(_fc_part("get_weather", {}, b"b")),
    ]
    engine = _make_cloud_engine(google_client=client)
    engine._thought_sigs = {}
    first = _generate(
        engine, [Message(role=Role.USER, content="1")], monkeypatch, tools=_TOOLS
    )
    second = _generate(
        engine, [Message(role=Role.USER, content="2")], monkeypatch, tools=_TOOLS
    )
    a, b = first["tool_calls"][0]["id"], second["tool_calls"][0]["id"]
    assert a != b
    assert engine._thought_sigs[a] == b"a" and engine._thought_sigs[b] == b"b"


# -- tool results keep the right function name -------------------------------


def _tool_round(call_id: str) -> list[Message]:
    return [
        Message(role=Role.USER, content="weather in Chennai"),
        Message(
            role=Role.ASSISTANT,
            content="",
            tool_calls=[
                ToolCall(
                    id=call_id, name="get_weather", arguments='{"city": "Chennai"}'
                )
            ],
        ),
        # Tool result with only tool_call_id, as KIM's brain sends it.
        Message(role=Role.TOOL, content="31 C", tool_call_id=call_id),
    ]


def test_generate_tool_result_without_name_uses_call_name(
    monkeypatch: pytest.MonkeyPatch,
):
    client = MagicMock()
    client.models.generate_content.return_value = _response()
    engine = _make_cloud_engine(google_client=client)
    engine._thought_sigs = {"call-1": b"sig"}
    _generate(engine, _tool_round("call-1"), monkeypatch, tools=_TOOLS)
    contents = client.models.generate_content.call_args.kwargs["contents"]
    model_turn, result_turn = contents[1], contents[2]
    assert model_turn["parts"][0]["function_call"]["name"] == "get_weather"
    assert model_turn["parts"][0]["thought_signature"] == b"sig"
    assert result_turn["parts"][0]["function_response"]["name"] == "get_weather"
    assert result_turn["parts"][0]["function_response"]["response"] == {
        "result": "31 C"
    }


@pytest.mark.asyncio
async def test_stream_full_tool_result_without_name_uses_call_name(
    monkeypatch: pytest.MonkeyPatch,
):
    client = MagicMock()
    client.models.generate_content_stream.return_value = iter(
        [_google_stream_chunk(text="It is 31 C.")]
    )
    engine = _make_cloud_engine(google_client=client)
    engine._thought_sigs = {}
    await _stream_full(engine, _tool_round("call-9"), monkeypatch)
    contents = client.models.generate_content_stream.call_args.kwargs["contents"]
    assert contents[2]["parts"][0]["function_response"]["name"] == "get_weather"


def test_explicit_tool_name_still_wins(monkeypatch: pytest.MonkeyPatch):
    client = MagicMock()
    client.models.generate_content.return_value = _response()
    engine = _make_cloud_engine(google_client=client)
    engine._thought_sigs = {}
    messages = _tool_round("call-2")
    messages[2] = Message(
        role=Role.TOOL, content="31 C", tool_call_id="call-2", name="weather_v2"
    )
    _generate(engine, messages, monkeypatch, tools=_TOOLS)
    contents = client.models.generate_content.call_args.kwargs["contents"]
    assert contents[2]["parts"][0]["function_response"]["name"] == "weather_v2"
