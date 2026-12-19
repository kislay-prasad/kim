"""Validate downloaded ZIPs without extracting or running any file."""

import hashlib
import runpy
import zipfile
from pathlib import Path

import pytest

verify = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "deploy/windows/check_artifact.py")
)["verify"]


@pytest.mark.parametrize("fault", ["", "zip", "payload", "checksum", "extra", "path"])
def test_unsigned_installer_verification(tmp_path, fault):
    archive = tmp_path / "artifact.zip"
    name = "KIM_1.0.1_x64-setup.exe"
    if fault == "path":
        name = "../" + name
    digest = hashlib.sha256(b"fixture").hexdigest()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(name, b"changed" if fault == "payload" else b"fixture")
        checksum = "0" * 64 if fault == "checksum" else digest
        bundle.writestr("SHA256SUMS", f"{checksum}  {name}\r\n")
        if fault == "extra":
            bundle.writestr("unexpected", "extra")
    outer = hashlib.sha256(archive.read_bytes()).hexdigest()
    if fault:
        with pytest.raises(ValueError):
            verify(archive, "0" * 64 if fault == "zip" else outer, digest)
    else:
        assert verify(archive, outer, digest) == name
