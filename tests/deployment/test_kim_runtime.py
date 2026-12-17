"""Exercise the Windows runtime layout on synthetic trees, without binaries."""

import runpy
from pathlib import Path

import pytest

stage = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "deploy/windows/stage_runtime.py")
)["stage"]


@pytest.fixture
def layout(tmp_path):
    base, packages, out, marker = (
        tmp_path / name for name in ("base", "packages", "KIM runtime", "KIM_BACKEND")
    )
    for name in (
        "python.exe",
        "python312.dll",
        "python3.dll",
        "DLLs/demo.pyd",
        "Lib/os.py",
        "Lib/site-packages/unrelated.py",
        "LICENSE.txt",
        "vcruntime140.dll",
    ):
        path = base / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b"fixture")
    (packages / "ultron/server").mkdir(parents=True)
    (packages / "ultron/server/ultron_brain.py").write_text("fixture")
    marker.write_text("kim-desktop-v1")
    return base, packages, out, marker


def test_runtime_only_uses_locked_site_packages(layout):
    stage(*layout)
    out = layout[2]
    for path in (
        "python.exe",
        "python312.dll",
        "python3.dll",
        "DLLs/demo.pyd",
        "Lib/os.py",
        "Lib/site-packages/ultron/server/ultron_brain.py",
        "KIM_BACKEND",
        "LICENSE.txt",
        "vcruntime140.dll",
    ):
        assert (out / path).is_file()
    assert not (out / "Lib/site-packages/unrelated.py").exists()
    with pytest.raises(FileExistsError):
        stage(*layout)


def test_runtime_rejects_editable_or_recursive_inputs(layout):
    base, packages, out, marker = layout
    with pytest.raises(ValueError, match="outside"):
        stage(base, packages, base / "nested", marker)
    (packages / "editable.pth").write_text("other")
    with pytest.raises(ValueError, match="Editable"):
        stage(*layout)
    assert not out.exists()


def test_runtime_rejects_redirect(layout):
    base, packages, out, marker = layout
    try:
        (packages / "redirect.py").symlink_to(marker)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ValueError, match="redirected"):
        stage(*layout)
    assert not (out / "KIM_BACKEND").exists()
