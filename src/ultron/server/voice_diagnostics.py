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


def _connection() -> tuple[int, bool, int | None]:
    """Use Windows' existing connection state without reading network names."""
    from winrt.windows.networking.connectivity import NetworkInformation

    profile = NetworkInformation.get_internet_connection_profile()
    if profile is None:
        profile = max(
            NetworkInformation.get_connection_profiles(),
            key=lambda item: int(item.get_network_connectivity_level()),
            default=None,
        )
    if profile is None:
        return 0, False, None
    level = int(profile.get_network_connectivity_level())
    wireless = profile.is_wlan_connection_profile
    bars = None
    if wireless and level:
        try:
            bars = profile.get_signal_bars()
        except (AttributeError, OSError, RuntimeError):
            pass
    return level, wireless, bars


def connectivity() -> str:
    try:
        level, wireless, bars = _connection()
    except (ImportError, OSError, AttributeError, RuntimeError, TypeError, ValueError):
        return "Connection status unavailable. Check Windows network settings."
    if level == 0:
        return "Windows reports no connection. Check Wi-Fi, airplane mode or Ethernet."
    status = {
        1: "Windows sees a local network without internet access.",
        2: "Windows reports limited internet access. Check for a sign-in prompt.",
        3: "Windows reports internet access.",
    }.get(level, "Windows could not classify this connection.")
    if wireless:
        status += " The active connection uses Wi-Fi."
        if bars is not None and 0 <= bars <= 5:
            status += f" Signal strength is {bars} of 5 bars."
            if bars <= 2:
                status += " Weak signal may cause slowdowns. Try moving closer."
    else:
        status += " This connection is not Wi-Fi."
    return status + " DNS and actual download speed were not tested."
