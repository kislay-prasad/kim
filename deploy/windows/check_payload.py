"""Compare an extracted NSIS payload with the original staged Windows build."""

from __future__ import annotations

import argparse
import hashlib
import json
import stat
from pathlib import Path


def _mode(path: Path) -> int:
    info = path.lstat()
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Redirected payload entry: {path}")
    return info.st_mode


def _digest(path: Path) -> str:
    if not stat.S_ISREG(_mode(path)):
        raise ValueError(f"Expected a regular file: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _inventory(directory: Path) -> dict[str, str]:
    if not stat.S_ISDIR(_mode(directory)):
        raise ValueError(f"Expected directory: {directory}")
    files = {}
    pending = [directory]
    while pending:
        for path in pending.pop().iterdir():
            if stat.S_ISDIR(_mode(path)):
                pending.append(path)
            else:
                files[path.relative_to(directory).as_posix()] = _digest(path)
    return files


def verify(runtime: Path, launcher: Path, extracted: Path) -> dict[str, str | int]:
    if not stat.S_ISDIR(_mode(extracted)):
        raise ValueError("Missing extracted installation directory")
    original = _inventory(runtime)
    if not {"python.exe", "KIM_BACKEND", "python312.dll"} <= original.keys():
        raise ValueError("Incomplete reference runtime")
    payload = extracted / "kim-runtime"
    if payload.samefile(runtime):
        raise ValueError("Use an independent extraction")
    packed = _inventory(payload)
    if original != packed:
        changed = sorted(
            name
            for name in original.keys() | packed.keys()
            if original.get(name) != packed.get(name)
        )
        raise ValueError(f"Runtime differs in {len(changed)} files: {changed[:5]}")
    expected = _digest(launcher)
    if _digest(extracted / launcher.name) != expected:
        raise ValueError("Desktop executable differs from the build")
    manifest = json.dumps(original, sort_keys=True).encode()
    return {
        "launcher_sha256": expected,
        "runtime_files": len(packed),
        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("launcher", type=Path)
    parser.add_argument("extracted", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.runtime, args.launcher, args.extracted)))
