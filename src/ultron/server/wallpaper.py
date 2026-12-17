"""Offline procedural landscape templates. Never change the Windows background."""

from __future__ import annotations

import io
import math
import os
import re
import threading
from typing import Any

from ultron.server import voice_files as files

_COMMAND = re.compile(
    r"(?:make|create|draw) (?:a |an )?(sunset|midnight|dawn) (?:mountain )?wallpaper",
    re.I,
)
_PALETTES = {
    "sunset": (
        "343260",
        "cc5d78",
        "ffbb81",
        "fff1b9",
        "ac5162",
        "813e5e",
        "532e53",
        "281e40",
        "100e28",
    ),
    "midnight": (
        "070f2e",
        "203781",
        "49a5ac",
        "d0fffb",
        "386589",
        "29537c",
        "1a3864",
        "101e47",
        "060d21",
    ),
    "dawn": (
        "355878",
        "f2a88e",
        "ffe7a3",
        "fffdea",
        "c7847a",
        "976979",
        "695475",
        "373957",
        "16243b",
    ),
}
_BUSY = threading.Lock()


def requested(text: str) -> bool:
    return bool(_COMMAND.fullmatch(text))


def prepare(text: str) -> str | dict[str, Any]:
    match = _COMMAND.fullmatch(text)
    folder = files._folder("Pictures")
    if not match or folder is None:
        return "The local Pictures folder is unavailable."
    style = match[1].lower()
    for number in range(1, 101):
        target = folder / f"KIM {style} {number}.png"
        if not os.path.lexists(target):
            break
    else:
        return "No free wallpaper filename. Nothing overwritten."
    parent = files._parent_id(target)
    if not parent:
        return "Cannot verify Pictures."
    return {
        "action": "local_files",
        "args": {
            "wallpaper": style,
            "target": target,
            "parent": parent,
            "variant": number,
        },
        "confirm": (
            f"Render the {style} landscape locally and save Pictures/{target.name} "
            "at 1920 by 1080? Your desktop stays unchanged. Say yes or cancel."
        ),
    }


def render(style: str, variant: int, stop: threading.Event) -> bytes:
    import numpy as np
    from PIL import Image, ImageDraw

    width, height = 1920, 1080
    rng = np.random.default_rng(variant)
    colors = ["#" + c for c in _PALETTES[style]]
    palette = np.array([tuple(bytes.fromhex(c[1:])) for c in colors[:3]])
    gradient = np.stack(
        [np.interp(np.arange(height), [0, 460, 780], channel) for channel in palette.T],
        axis=1,
    )
    image = Image.fromarray(
        np.repeat(gradient.astype("uint8")[:, None, :], width, axis=1)
    )
    draw = ImageDraw.Draw(image, "RGBA")
    cx = int(rng.integers(1070, 1450))
    cy = 368 if style == "midnight" else 483
    if style == "midnight":
        for x, y in rng.integers([0, 0], [width, 490], size=(600, 2)):
            draw.ellipse(
                (x, y, x + 1, y + 1), fill=(232, 251, 255, int(rng.integers(40, 230)))
            )
    for r in range(275, 100, -5):
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=colors[3] + "03")
    draw.ellipse((cx - 98, cy - 98, cx + 98, cy + 98), fill=colors[3])
    xs = np.arange(width)
    for depth, color in enumerate(colors[4:]):
        if stop.is_set():
            raise InterruptedError
        offset = 535 + depth * 110
        ridge = offset + 75 * np.cos((xs - cx) / 300 + depth * 1.8)
        for step, amplitude in ((240, 58), (70, 24), (18, 9), (4, 3)):
            knots = np.arange(0, width + step, step)
            ridge += np.interp(
                xs, knots, rng.uniform(-amplitude, amplitude, len(knots))
            )
        draw.polygon(
            [(0, height), *enumerate(ridge.astype(int).tolist()), (width, height)],
            fill=color,
        )
        if depth >= 3:
            for x in range(0, width, 4):
                base = int(ridge[x]) + 8
                h = int(rng.integers(10, 36) * (depth - 2))
                for tier in range(3):
                    y = base - h + tier * h // 5
                    span = math.ceil(h * (0.08 + tier * 0.045))
                    draw.polygon(
                        [(x, y), (x - span, y + h // 2), (x + span, y + h // 2)],
                        fill=color,
                    )
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def execute(args: dict[str, Any]) -> str:
    target = args["target"]
    stop = args["stop"]
    if not _BUSY.acquire(blocking=False):
        return "Another wallpaper is rendering."
    try:
        if stop.is_set():
            return "Stopped."
        data = render(args["wallpaper"], args["variant"], stop)
        if stop.is_set() or files._parent_id(target) != args["parent"]:
            return "Stopped or Pictures changed."
        with target.open("xb") as stream:
            stream.write(data)
        if not files.inspect_file(target) or target.read_bytes() != data:
            return "Could not verify the new wallpaper."
        return f"Saved {target.name} in Pictures. The desktop is unchanged."
    except FileExistsError:
        return "Destination occupied. Nothing overwritten."
    except InterruptedError:
        return "Stopped before saving."
    except (ImportError, OSError, ValueError):
        return "Could not render or save the local wallpaper."
    finally:
        _BUSY.release()
