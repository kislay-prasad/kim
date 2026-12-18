"""Check installed speech packages and local services without running models."""

from __future__ import annotations

import importlib.util
import os
import re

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


def dns_requested(text: str) -> bool:
    return bool(
        re.fullmatch(
            r"(?:check|diagnose) (?:my )?d ?n ?s(?: timeouts?)?"
            r"|is (?:my )?d ?n ?s (?:working|down)",
            text,
            re.I,
        )
    )


def _recent_dns_timeout() -> bool:
    """Read only event presence. Never render the event payload or query a host."""
    import ctypes
    from ctypes import wintypes

    api = ctypes.WinDLL("wevtapi.dll", use_last_error=True, winmode=0x800)
    handle = wintypes.HANDLE
    word = wintypes.DWORD
    api.EvtQuery.argtypes = [handle, wintypes.LPCWSTR, wintypes.LPCWSTR, word]
    api.EvtQuery.restype = handle
    api.EvtNext.argtypes = [
        handle,
        word,
        ctypes.POINTER(handle),
        word,
        word,
        ctypes.POINTER(word),
    ]
    api.EvtNext.restype = wintypes.BOOL
    api.EvtClose.argtypes = [handle]
    api.EvtClose.restype = wintypes.BOOL

    query = (
        "*[System[Provider[@Name='Microsoft-Windows-DNS-Client'] "
        "and EventID=1014 and TimeCreated[timediff(@SystemTime) <= 300000]]]"
    )
    # EvtQueryChannelPath | EvtQueryReverseDirection, newest first.
    cursor = api.EvtQuery(None, "System", query, 0x201)
    if not cursor:
        raise ctypes.WinError(ctypes.get_last_error())
    event = handle()
    count = word()
    try:
        if not api.EvtNext(cursor, 1, ctypes.byref(event), 500, 0, ctypes.byref(count)):
            error = ctypes.get_last_error()
            if error == 259:  # ERROR_NO_MORE_ITEMS
                return False
            raise ctypes.WinError(error)
        if count.value != 1 or not event.value:
            raise OSError("Unexpected event count")
        return True
    finally:
        if event.value:
            api.EvtClose(event)
        api.EvtClose(cursor)


def dns_status() -> str:
    try:
        level, _, _ = _connection()
        if level == 0:
            return "Windows reports no connection. Reconnect before checking DNS."
        if level == 2:
            return "Windows reports limited access. Check for a sign-in prompt first."
        if level not in (1, 3):
            return "Windows could not classify the connection. DNS status is unknown."
        timeout = _recent_dns_timeout()
    except (ImportError, OSError, AttributeError, RuntimeError, TypeError, ValueError):
        return "Windows DNS history unavailable. Check Windows network settings."

    if not timeout:
        return (
            "No DNS timeout was logged in the last five minutes. "
            "This does not confirm that DNS is working now."
        )
    return (
        "Windows logged a DNS timeout in the last five minutes. "
        "A site name could not be resolved in time. "
        "If this keeps happening, check your router or VPN. "
        "I did not run a live test."
    )


def speech_models() -> str:
    """Inspect files only. Never disclose model paths or load the microphone."""
    from ultron.whisper_cache import recording_model, tray_speech_model, tray_wake_model

    missing = []
    for label, resolve in (
        ("tray wake word", tray_wake_model),
        ("tray dictation", tray_speech_model),
        ("recording transcription", recording_model),
    ):
        try:
            resolve()
        except ImportError:
            return "Local Whisper support is missing. Repair the speech installation."
        except (OSError, ValueError, RuntimeError):
            missing.append(label)
    if missing:
        return (
            "Whisper files are missing or inaccessible for "
            + ", ".join(missing)
            + ". Check the local model cache and try again. Nothing was downloaded."
        )
    return (
        "Whisper files are present for the tray and recording transcription. "
        "I have not tested the microphone or recognition."
    )
