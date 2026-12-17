"""Bridge the synchronous voice loop to the existing Gemini stream adapter."""

from __future__ import annotations

import asyncio
import os
from typing import Any

from ultron.core.types import Message, Role, ToolCall
from ultron.engine.cloud import CloudEngine
from ultron.server.ultron_safety import redact


class _DirectGemini(CloudEngine):
    """Initialize only the approved Google client for this request."""

    def _init_clients(self) -> None:
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise RuntimeError("Gemini is not configured.")
        from google import genai

        self._google_client = genai.Client(api_key=key, vertexai=False)


def stream(messages: list[dict[str, Any]], tools: list[dict[str, Any]]):
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    if not model.startswith("gemini-"):
        raise ValueError("Expected a Gemini model")
    engine = _DirectGemini()
    try:
        history = []
        for item in messages:
            calls = []
            for call in item.get("tool_calls") or []:
                fn = call["function"]
                calls.append(ToolCall(call["id"], fn["name"], redact(fn["arguments"])))
                if signature := call.get("thought_signature"):
                    engine._thought_sigs[call["id"]] = signature
            history.append(
                Message(
                    role=Role(item["role"]),
                    content=redact(item.get("content") or ""),
                    tool_call_id=item.get("tool_call_id"),
                    tool_calls=calls or None,
                )
            )

        chunks = engine._stream_full_google(
            history, model=model, temperature=0.6, max_tokens=700, tools=tools
        )
        text = []
        received = []
        # FastAPI serves the sync response generator in a worker thread.
        with asyncio.Runner() as runner:
            try:
                while True:
                    try:
                        chunk = runner.run(anext(chunks))
                    except StopAsyncIteration:
                        break
                    if chunk.content:
                        text.append(chunk.content)
                        yield chunk.content
                    received.extend(chunk.tool_calls or [])
            finally:
                runner.run(chunks.aclose())
        return {"role": "assistant", "content": "".join(text), "tool_calls": received}
    finally:
        engine._google_client.close()
