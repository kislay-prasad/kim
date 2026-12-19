"""Compare a downloaded test installer with the original CI digests."""

from __future__ import annotations

import argparse
import hashlib
import re
import zipfile
from pathlib import Path


def verify(archive: Path, zip_hash: str, installer_hash: str) -> str:
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != zip_hash:
            raise ValueError("Unexpected artifact digest")
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        if len(names) != 2 or "SHA256SUMS" not in names:
            raise ValueError("Expected exactly an installer and checksum")
        names.remove("SHA256SUMS")
        name = names[0]
        if not re.fullmatch(r"KIM_[0-9A-Za-z.+-]+_x64-setup\.exe", name):
            raise ValueError("Unexpected installer filename")
        if bundle.getinfo("SHA256SUMS").file_size > 512:
            raise ValueError("Unexpected checksum file size")
        checksum = bundle.read("SHA256SUMS").decode("ascii").splitlines()
        if checksum != [f"{installer_hash}  {name}"]:
            raise ValueError("Checksum does not match the build")
        with bundle.open(name) as installer:
            if hashlib.file_digest(installer, "sha256").hexdigest() != installer_hash:
                raise ValueError("Installer does not match the build")
    return name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("zip_hash")
    parser.add_argument("installer_hash")
    args = parser.parse_args()
    (archive,) = (p for p in args.directory.rglob("*") if p.is_file())
    filename = verify(archive, args.zip_hash, args.installer_hash)
    print(f"Verified downloaded artifact and {filename} against both build digests")
