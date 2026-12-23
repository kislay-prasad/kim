"""Bounded integer and clock recognition for deterministic local voice commands."""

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


_DIGITAL = re.compile(r"([0-9]{1,2})(?::([0-9]{2}))?", re.I)
_PERIOD = re.compile(r"([ap])\.?m\.?$", re.I)


def clock(value: str) -> tuple[int, int] | None:
    text = value.lower().strip()
    if text in {"noon", "midnight"}:
        return (12 if text == "noon" else 0), 0
    period = _PERIOD.search(text)
    if period:
        text = text[: period.start()].rstrip()
    if digital := _DIGITAL.fullmatch(text):
        h, m = int(digital[1]), int(digital[2] or 0)
    else:
        # Spoken twelve-hour times need an explicit period.
        if not period:
            return None
        hour, _, minute = text.partition(" ")
        h = number(hour)
        m = number(minute.removeprefix("oh ")) if minute else 0
        if h is None or m is None or (minute.startswith("oh ") and m > 9):
            return None
    if h > 23 or m > 59 or (period and not 1 <= h <= 12):
        return None
    if period:
        h = h % 12 + (12 if period[1] == "p" else 0)
    return h, m
