"""Offline, data-only numeric conversions with user-pinned Ed25519 publishers."""

from __future__ import annotations

import base64
import json
import re
from decimal import Decimal
from typing import Any

from ultron.core.paths import get_config_dir
from ultron.security.signing import verify
from ultron.server import voice_files as files
from ultron.server.ultron_safety import _lock, db

_LEARN = re.compile(
    r"(?:learn|propose) (?:a )?(?:conversion|skill) from file " + files._NUMBER, re.I
)
_GUARD = re.compile(
    r"(?:review|install|update|remove|run|list) (?:signed |installed )?skills?\b", re.I
)
_FILE = re.compile(
    r"(?:review|install|update) (?:signed )?skill file " + files._NUMBER, re.I
)
_NAME = r"[a-z][a-z0-9]{1,23}"
_USE = re.compile(
    r"run skill (" + _NAME + r") (?:on |with )?(-?\d{1,9}(?:\.\d{1,6})?)", re.I
)
_REMOVE = re.compile(r"remove skill (" + _NAME + r")", re.I)
_REFUSED = "Skill unavailable. Check format, publisher trust, signature and test."


def requested(text: str) -> bool:
    return bool(
        _GUARD.match(text)
        or re.match(r"(?:learn|propose) (?:a )?(?:conversion|skill)\b", text, re.I)
    )


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _verified(raw: bytes) -> dict[str, Any]:
    if len(raw) > 4096:
        raise ValueError
    package = json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
    if not isinstance(package, dict) or set(package) != {"manifest", "signature"}:
        raise ValueError
    data = package["manifest"]
    if not isinstance(data, dict) or set(data) != {
        "format",
        "name",
        "publisher",
        "version",
        "permissions",
        "factor",
        "offset",
        "test",
    }:
        raise ValueError
    if data["format"] != "kim.linear.v1" or data["permissions"] != []:
        raise ValueError
    for k in ("name", "publisher"):
        if not re.fullmatch(_NAME, data[k]):
            raise ValueError
    for k in ("factor", "offset", "version"):
        if type(data[k]) is not int or abs(data[k]) > 1000000:
            raise ValueError
    if data["version"] < 1 or data["factor"] == 0:
        raise ValueError
    case = data["test"]
    if (
        not isinstance(case, list)
        or len(case) != 2
        or any(type(x) is not int or abs(x) > 10**12 for x in case)
        or case[0] * data["factor"] + data["offset"] != case[1]
    ):
        raise ValueError
    trust = get_config_dir() / "skill-publishers.json"
    pins = json.loads(trust.read_text(encoding="utf8"), object_pairs_hook=_unique)
    public = base64.b64decode(pins[data["publisher"]], validate=True)
    signature = base64.b64decode(package["signature"], validate=True)
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    if not verify(canonical, signature, public):
        raise ValueError
    return data


def prepare(session: str, text: str) -> str | dict[str, Any]:
    if match := _LEARN.fullmatch(text):
        entry = files.lookup(session, files._number(match[1]))
        if (
            not entry
            or entry.path.suffix.lower() not in {".txt", ".md"}
            or entry.version[2] > 65536
        ):
            return "Choose a short local Markdown or text file with examples."
        args = {"skill": "learn", "entry": entry}
        prompt = (
            f"Read {entry.label} locally to infer a conversion? Saving needs approval."
        )
    elif match := _FILE.fullmatch(text):
        entry = files.lookup(session, files._number(match[1]))
        if (
            not entry
            or entry.path.suffix.lower() != ".kimskill"
            or entry.version[2] > 4096
        ):
            return "Choose a signed kimskill file up to 4 KiB from your last search."
        args = {"skill": "review", "entry": entry}
        prompt = f"Verify {entry.label} locally? Installation needs approval too."
    elif re.fullmatch(r"list (?:installed )?skills", text, re.I):
        args = {"skill": "list"}
        prompt = "Read installed conversion skill names aloud?"
    elif (use := _USE.fullmatch(text)) or (remove := _REMOVE.fullmatch(text)):
        name = (use or remove)[1].lower()
        with _lock, db() as con:
            row = con.execute(
                "SELECT package FROM conversion_skills WHERE name=?", (name,)
            ).fetchone()
        if not row:
            return "No such installed conversion."
        args = {"skill": "run" if use else "remove", "name": name, "package": row[0]}
        if use:
            args["value"] = use[2]
            prompt = (
                f"Run local conversion {name} on {use[2]} with no extra permissions?"
            )
        else:
            prompt = f"Remove the installed conversion {name}?"
    else:
        return "Try install skill file one or list installed skills."
    return {
        "action": "local_files",
        "args": args,
        "confirm": prompt + " Say yes or cancel.",
    }


def review(entry: files.File) -> tuple[str, dict[str, Any]] | str:
    try:
        raw = files._checked_text(entry)
        data = _verified(raw)
        with _lock, db() as con:
            previous = con.execute(
                "SELECT publisher,version FROM conversion_skills WHERE name=?",
                (data["name"],),
            ).fetchone()
        if previous and (
            previous[0] != data["publisher"] or previous[1] >= data["version"]
        ):
            return "Refused a different publisher or non-increasing version."
        label = "Update" if previous else "Install"
        prompt = (
            f"{label} {data['name']} version {data['version']} by {data['publisher']}? "
            f"Multiply by {data['factor']} and add {data['offset']}. "
            "Signed conversion. Test passed. No extra permissions. Say yes or cancel."
        )
        return prompt, {"skill": "install", "package": raw, "previous": previous}
    except (ValueError, TypeError, KeyError, OSError, RecursionError, ImportError):
        return _REFUSED


def execute(args: dict[str, Any]) -> str:
    operation = args["skill"]
    if operation == "save_proposal":
        from ultron.server import conversion_proposal

        return conversion_proposal.save(args)
    try:
        with _lock, db() as con:
            con.execute("BEGIN IMMEDIATE")
            if operation == "list":
                names = con.execute(
                    "SELECT name FROM conversion_skills ORDER BY name LIMIT 20"
                )
                return ", ".join(n for (n,) in names) or "No installed conversions."
            raw = args["package"]
            if operation == "remove":
                deleted = con.execute(
                    "DELETE FROM conversion_skills WHERE name=? AND package=?",
                    (args["name"], raw),
                )
                return "Conversion removed." if deleted.rowcount else "Skill changed."
            data = _verified(raw)
            name = data["name"]
            if operation == "install":
                current = con.execute(
                    "SELECT publisher,version FROM conversion_skills WHERE name=?",
                    (name,),
                ).fetchone()
                if current != args["previous"]:
                    return "Installed version changed. Review again."
                con.execute(
                    "INSERT OR REPLACE INTO conversion_skills VALUES (?,?,?,?)",
                    (name, data["publisher"], data["version"], raw),
                )
                return f"Installed {name} version {data['version']}."
            if (
                operation != "run"
                or name != args["name"]
                or not con.execute(
                    "SELECT 1 FROM conversion_skills WHERE name=? AND package=?",
                    (name, raw),
                ).fetchone()
            ):
                return "Skill changed. Review again."
            value = Decimal(args["value"]) * data["factor"] + data["offset"]
            return f"{name} result is {value:f}."
    except (ValueError, TypeError, KeyError, OSError, RecursionError, ImportError):
        return _REFUSED
