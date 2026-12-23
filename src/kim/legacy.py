"""Names used before the product became KIM.

Only for finding what an earlier install already saved. Nothing here is shown.
"""

from __future__ import annotations

import os
import re
from collections.abc import MutableMapping
from pathlib import Path

HOME_DIR = ".openjarvis"
XDG_SUBDIR = "openjarvis"
_ENV_PREFIXES = ("OPENJARVIS_", "ULTRON_")
_FILES = {"kim.db": "ultron.db", "kim-look.json": "ultron-look.json"}
_VALUE = re.compile(r'(=\s*)"(?:ultron|openjarvis|jarvis)"')


# The old name as a word of its own, not part of a link or file name.
_NAME = re.compile(r"(?<![/\w.-])(?:Open ?)?(?:Ultron|Jarvis)\b(?![/-]|\.\w)")


def current_name(text: str) -> str:
    """A persona or notes file written before the rename, read with today's name."""
    return _NAME.sub("KIM", text)


def carry_environment(env: MutableMapping[str, str] = os.environ) -> None:
    """Apply settings given under an old prefix, never over a current one."""
    for name, value in list(env.items()):
        for prefix in _ENV_PREFIXES:
            if name.startswith(prefix):
                env.setdefault("KIM_" + name[len(prefix) :], value)


def data_file(folder: Path, name: str) -> Path:
    """The saved file, under its old name when that is the one that exists."""
    current = folder / name
    old = folder / _FILES[name]
    return old if old.exists() and not current.exists() else current


def current_config(text: str) -> str:
    """Read an earlier config whose values name the old agent or persona."""
    return _VALUE.sub(r'\1"kim"', text)
