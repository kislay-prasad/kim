"""Infer an unsigned, data-only conversion from documented integer examples."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from ultron.server import voice_files as files

_EXAMPLE = re.compile(
    r"([a-z][a-z0-9]{1,23})\((-?\d{1,9})\)\s*(?:->|=>)\s*(-?\d{1,12})"
)
_HELP = (
    "Give three distinct examples of one linear conversion. "
    "For example, seconds(2) -> 120, one per line."
)


def infer(lines: list[str]) -> dict[str, Any]:
    samples: dict[int, int] = {}
    name = ""
    for line in lines:
        line = line.strip().strip("`")
        if "->" not in line and "=>" not in line:
            continue
        match = _EXAMPLE.fullmatch(line)
        if not match or (name and name != match[1]):
            raise ValueError
        name = match[1]
        x, y = int(match[2]), int(match[3])
        if x in samples and samples[x] != y:
            raise ValueError
        samples[x] = y
    if len(samples) < 3:
        raise ValueError
    (a, b), (c, d), *checks = samples.items()
    factor, remainder = divmod(d - b, c - a)
    offset = b - a * factor
    if (
        remainder
        or not 1 <= abs(factor) <= 1000000
        or abs(offset) > 1000000
        or any(x * factor + offset != y for x, y in checks)
    ):
        raise ValueError
    return {
        "format": "kim.linear.v1",
        "name": name,
        "publisher": "local",
        "version": 1,
        "permissions": [],
        "factor": factor,
        "offset": offset,
        "test": list(checks[0]),
    }


def review(entry: files.File) -> tuple[str, dict[str, Any]] | str:
    try:
        data = infer(files._read_lines(entry))
    except (ValueError, OSError):
        return _HELP
    target = entry.path.with_suffix(".proposal.json")
    parent = files._parent_id(target)
    if not parent or os.path.lexists(target):
        return "Proposal destination unavailable. No files overwritten."
    prompt = (
        f"{data['name']}. Multiply by {data['factor']} and add {data['offset']}. "
        f"All examples match. No permissions. Save unsigned {target.name} "
        "beside the source? No installation. Say yes or cancel."
    )
    return prompt, {
        "skill": "save_proposal",
        "entry": entry,
        "parent": parent,
        "data": data,
    }


def save(args: dict[str, Any]) -> str:
    entry = args["entry"]
    target = entry.path.with_suffix(".proposal.json")
    try:
        if (
            files._parent_id(target) != args["parent"]
            or infer(files._read_lines(entry)) != args["data"]
        ):
            return "Source or folder changed. Review again."
        payload = (json.dumps(args["data"], indent=2, sort_keys=True) + "\n").encode()
        with target.open("xb") as output:
            output.write(payload)
        if not files.inspect_file(target) or target.read_bytes() != payload:
            return "Check the proposal file. Could not verify it."
        return "Saved unsigned proposal. Publisher review and signing required."
    except FileExistsError:
        return "Destination occupied. Nothing overwritten."
    except (ValueError, OSError):
        return "Source changed or proposal could not be saved."
