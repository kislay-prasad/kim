"""Owner's on/off switches for online model services.

Every service is off until the owner turns it on. A saved or ambient API key
is not permission. Nothing here holds a secret, and an unreadable or damaged
settings file means everything is off.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from ultron.core.paths import get_config_dir

SERVICES = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "google": "Google Gemini",
    "openrouter": "OpenRouter",
    "atlascloud": "Atlas Cloud",
    "minimax": "MiniMax",
    "deepseek": "DeepSeek",
}

_LOCK = threading.Lock()


class OnlineServiceOff(RuntimeError):
    """A request needed an online service the owner has not turned on."""


def _path() -> Path:
    return get_config_dir() / "online-services.json"


def _enabled() -> set[str]:
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))["enabled"]
        return {name for name in saved if name in SERVICES}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def is_enabled(service: str) -> bool:
    return service in _enabled()


def require(service: str) -> None:
    if not is_enabled(service):
        name = SERVICES.get(service, service)
        raise OnlineServiceOff(
            f"{name} is turned off. Turn it on in Settings, under Online services."
        )


def set_enabled(service: str, enabled: bool) -> None:
    if service not in SERVICES:
        raise ValueError("Unknown online service")
    with _LOCK:
        names = _enabled()
        names.add(service) if enabled else names.discard(service)
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"enabled": sorted(names)}), encoding="utf-8")
        os.replace(temporary, path)


def status() -> list[dict[str, object]]:
    names = _enabled()
    return [
        {"id": key, "name": label, "enabled": key in names}
        for key, label in SERVICES.items()
    ]
