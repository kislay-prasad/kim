"""Check installed speech packages and local services without running models."""

from __future__ import annotations

import importlib.util
import os

import httpx


def local_endpoint(url: str) -> bool:
    try:
        parsed = httpx.URL(url)
    except httpx.InvalidURL:
        return False
    return (
        parsed.scheme in {"http", "https"}
        and parsed.host in {"127.0.0.1", "localhost", "::1"}
        and parsed.path == "/"
        and not (parsed.userinfo or parsed.query or parsed.fragment)
    )


def _ollama(url: str, model: str) -> str:
    if not local_endpoint(url):
        return "Use a loopback address for Ollama."
    try:
        response = httpx.get(
            f"{url}/api/tags", timeout=2, follow_redirects=False, trust_env=False
        )
        response.raise_for_status()
        models = response.json()["models"]
        names = {item["name"] for item in models}
        if model in names or model + ":latest" in names:
            return "Ollama lists the selected chat model."
        return "Ollama is running. Install the selected chat model before chatting."
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return "Ollama is not responding correctly. Check the local service and retry."


def report(url: str, model: str) -> dict[str, str]:
    def package(module: str, label: str) -> str:
        if importlib.util.find_spec(module) is None:
            return f"{label} is missing. Check your local speech installation."
        return f"{label} is installed. Audio quality has not been tested."

    key_present = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    return {
        "chat": _ollama(url, model),
        "input": package("faster_whisper", "Whisper"),
        "output": package("kokoro", "Kokoro"),
        "cloud": "Gemini key present, untested."
        if key_present
        else "Optional Gemini key absent.",
    }
