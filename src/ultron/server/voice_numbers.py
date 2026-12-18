"""Bounded integer recognition for deterministic local voice commands."""

from __future__ import annotations

import re

_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_SPOKEN = {name: i for i, name in enumerate(_SMALL)}
for _value, _name in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
):
    _SPOKEN[_name] = _value * 10
    for _unit in range(1, 10):
        _SPOKEN[f"{_name} {_SMALL[_unit]}"] = _value * 10 + _unit
_SPOKEN["one hundred"] = 100


def number(text: str) -> int | None:
    if re.fullmatch(r"[0-9]{1,12}", text):
        return int(text)
    return _SPOKEN.get(text.lower().replace("-", " "))
