"""No network or provider credentials required."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("fastapi")

from tests.engine.test_cloud_stream_full import (  # noqa: E402
    _google_stream_chunk,
    _google_types_modules,
)
from ultron.server import ultron_brain as brain  # noqa: E402


@pytest.fixture
def gemini(monkeypatch):
    modules = _google_types_modules()
    client = MagicMock()
    modules["google.genai"].Client = MagicMock(return_value=client)
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-only")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setattr(brain, "_DRAFTS", {})
    monkeypatch.setattr(brain, "_prefetch", lambda *a: None)
    monkeypatch.setattr(brain, "_tools", lambda: [])
    monkeypatch.setattr(
        brain, "_local", lambda *_: pytest.fail("unexpected provider switch")
    )
    return client


def test_gemini_tool_round_trip(gemini, monkeypatch):
    seen = []

    def run(conv, name, args, said):
        seen.append((name, args))
        return "test result"

    monkeypatch.setattr(brain, "_run_tool", run)
    call = SimpleNamespace(name="system_status", args={})
    part = SimpleNamespace(function_call=call, text=None, thought_signature=b"opaque")
    generate = gemini.models.generate_content_stream
    generate.side_effect = [
        [_google_stream_chunk(part)],
        [_google_stream_chunk(text="All done.")],
    ]
    messages = [{"role": "user", "content": "Give me a report"}]
    assert brain.reply("t", messages, local_only=False) == ("All done.", False)
    assert seen == [("system_status", {})]
    params = generate.call_args.kwargs
    assert params["model"] == "gemini-test"
    assert params["contents"][-2]["parts"][0]["thought_signature"] == b"opaque"
    result = params["contents"][-1]["parts"][0]["function_response"]
    assert result["name"] == "system_status"
    assert result["response"] == {"result": "test result"}
    assert gemini.close.call_count == 2


@pytest.mark.parametrize("partial", [False, True])
def test_gemini_failure_never_switches_models(gemini, partial):
    def broken():
        if partial:
            yield _google_stream_chunk(text="Partial answer")
        raise RuntimeError("private diagnostic")

    gemini.models.generate_content_stream.return_value = broken()
    text, _ = brain.reply(
        "test", [{"role": "user", "content": "tell me a story"}], local_only=False
    )
    assert "Gemini is unavailable" in text
    assert ("Partial answer" in text) == partial
    assert "private diagnostic" not in text
    gemini.close.assert_called_once()


def test_default_voice_stays_local(gemini, monkeypatch):
    monkeypatch.setattr(brain, "LOCAL_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(brain, "_local", lambda messages: {"content": "Local answer"})
    assert brain.reply("t", [{"role": "user", "content": "hello"}]) == (
        "Local answer",
        False,
    )
    assert brain._ReplyRequest(messages=[]).local_only
    gemini.models.generate_content_stream.assert_not_called()
