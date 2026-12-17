"""Check the archive comparison using temporary trees without running an installer."""

import runpy
import shutil
from pathlib import Path

import pytest

verify = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "deploy/windows/check_payload.py")
)["verify"]


@pytest.fixture
def payload(tmp_path):
    source = tmp_path / "build"
    runtime = source / "kim-runtime"
    launcher = source / "openjarvis-desktop.exe"
    (runtime / "Lib").mkdir(parents=True)
    launcher.write_bytes(b"launcher")
    for name in ["python.exe", "KIM_BACKEND", "python312.dll", "Lib/test.py"]:
        (runtime / name).write_text(name)
    extracted = shutil.copytree(source, tmp_path / "KIM unpacked")
    return runtime, launcher, extracted


def test_payload_hashes_are_stable(payload):
    report = verify(*payload)
    assert report["runtime_files"] == 4
    assert len(report["manifest_sha256"]) == 64
    assert report == verify(*payload)


@pytest.mark.parametrize("action", ["missing", "extra", "changed", "launcher"])
def test_payload_rejects_differences(payload, action):
    _, launcher, extracted = payload
    file = extracted / "kim-runtime/Lib/test.py"
    if action == "missing":
        file.unlink()
    elif action == "extra":
        file.with_name("other.py").write_text("extra")
    elif action == "launcher":
        (extracted / launcher.name).write_bytes(b"modified")
    else:
        file.write_text("Lib/fake.py")
    with pytest.raises(ValueError, match="differs"):
        verify(*payload)


def test_payload_requires_separate_tree(payload):
    runtime, launcher, _ = payload
    with pytest.raises(ValueError, match="independent"):
        verify(runtime, launcher, launcher.parent)


def test_payload_rejects_links_even_with_identical_contents(payload):
    runtime, _, extracted = payload
    file = extracted / "kim-runtime/Lib/test.py"
    file.unlink()
    try:
        file.symlink_to(runtime / "Lib/test.py")
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ValueError, match="Redirected"):
        verify(*payload)
