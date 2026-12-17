"""Assemble the locked non-editable Windows backend without a checkout at runtime."""

from __future__ import annotations

import argparse
import shutil
import stat
import sys
import sysconfig
from pathlib import Path


def _reject_redirect(path: Path) -> None:
    info = path.lstat()
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Refusing redirected runtime entry {path}")


def _copy(source: Path, destination: Path, *, stdlib: bool = False) -> None:
    _reject_redirect(source)
    if source.is_dir():
        destination.mkdir()
        for child in source.iterdir():
            if child.name == "__pycache__" or child.suffix == ".pyc":
                continue
            if stdlib and child.name.lower() == "site-packages":
                continue
            _copy(child, destination / child.name)
    elif source.is_file():
        shutil.copyfile(source, destination)
    else:
        raise ValueError(f"Unexpected runtime entry {source}")


def stage(base: Path, packages: Path, output: Path, marker: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if any(output.resolve().is_relative_to(src.resolve()) for src in (base, packages)):
        raise ValueError("Stage outside the source environment")
    if not (packages / "ultron/server/ultron_brain.py").is_file():
        raise ValueError("Install the project with uv sync --no-editable")
    if any(packages.glob("*.egg-link")) or any(packages.glob("*editable*.pth")):
        raise ValueError("Editable dependencies are not relocatable")
    _reject_redirect(base)
    _reject_redirect(packages)
    output.mkdir()
    for name in ("python.exe", "python312.dll", "python3.dll", "DLLs"):
        _copy(base / name, output / name)
    for pattern in ("vcruntime*.dll", "libcrypto*.dll", "libssl*.dll", "LICENSE*"):
        for path in base.glob(pattern):
            _copy(path, output / path.name)
    _copy(base / "Lib", output / "Lib", stdlib=True)
    _copy(packages, output / "Lib/site-packages")
    _copy(marker, output / "KIM_BACKEND")


def managed_base(prefix: Path, version: str) -> Path:
    """Use the exact uv install, never copy from its moving minor-version link."""
    exact = prefix.parent / f"cpython-{version}-windows-x86_64-none"
    _reject_redirect(exact)
    if not prefix.samefile(exact):
        raise ValueError("Unexpected managed interpreter location")
    return exact


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if (
        sysconfig.get_platform() != "win-amd64"
        or sys.version_info[:2] != (3, 12)
        or sys.base_prefix == sys.prefix
    ):
        raise SystemExit("Run using the locked Windows x64 Python 3.12 environment")
    stage(
        managed_base(Path(sys.base_prefix), ".".join(map(str, sys.version_info[:3]))),
        Path(sysconfig.get_path("purelib")),
        args.destination,
        Path(__file__).resolve().parents[2] / "KIM_BACKEND",
    )


if __name__ == "__main__":
    main()
