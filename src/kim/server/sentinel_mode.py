"""Persist the shared offline face or orb preference after explicit selection."""

from __future__ import annotations

import json
import time
from typing import Any

from kim.core.paths import get_config_dir
from kim.legacy import data_file

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "sentinel_mode",
            "description": (
                "Ask to switch KIM between the offline face (Sentinel "
                "mode; also called humanoid, human version, hologram, avatar) and "
                "the usual orb. on=true shows the humanoid, on=false the orb."
            ),
            "parameters": {
                "type": "object",
                "properties": {"on": {"type": "boolean"}},
            },
        },
    },
]
NAMES = {t["function"]["name"] for t in TOOLS}

_FILE = data_file(get_config_dir(), "kim-look.json")
_presence = {"state": "idle", "at": 0.0}


def look() -> str:
    try:
        return json.loads(_FILE.read_text())["look"]
    except Exception:
        return "orb"


def set_look(value: str) -> None:
    _FILE.parent.mkdir(parents=True, exist_ok=True)
    _FILE.write_text(json.dumps({"look": value}))


def set_presence(state: str) -> None:
    _presence.update(state=state, at=time.time())


def presence() -> dict[str, Any]:
    # A desktop app that stopped reporting is treated as idle.
    fresh = time.time() - _presence["at"] < 120
    return {"state": _presence["state"] if fresh else "idle", "look": look()}


def run(name: str, args: dict[str, Any], said: str) -> str | dict[str, Any]:
    if name != "sentinel_mode" or not isinstance(args.get("on"), bool):
        return "Choose the offline face or the orb."
    target = "humanoid" if args["on"] else "orb"
    previous = look()
    label = "offline face" if args["on"] else "orb"
    if previous == target:
        return f"Already using the {label}."
    return {
        "confirm": f"Switch to the {label} and save this choice? Say yes or cancel.",
        "action": name,
        "args": {"previous": previous, "target": target},
    }


def execute(action: str, args: dict[str, Any]) -> str:
    target = args.get("target")
    if action != "sentinel_mode" or target not in ("humanoid", "orb"):
        return "Choose the offline face or the orb."
    if look() != args.get("previous"):
        return "Appearance changed. Ask again."
    set_look(target)
    if look() != target:
        return "Could not verify the saved appearance."
    return "Using the offline face." if target == "humanoid" else "Using the orb."
