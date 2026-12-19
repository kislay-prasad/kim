"""Exercise the installer probe in separate processes with a disposable profile."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
PROBE = Path(__file__).resolve().parents[2] / "deploy/windows/check_offline.py"


def probe(profile, phase):
    return subprocess.run(
        [sys.executable, "-B", str(PROBE), phase, str(profile)],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "OPENJARVIS_HOME": str(profile.parent / "real")},
    )


def test_offline_restart(tmp_path):
    profile = tmp_path / "test profile"
    result = probe(profile, "create")
    assert result.returncode == 0, result.stderr
    result = probe(profile, "verify")
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "real").exists()


def test_probe_refuses_existing_profile(tmp_path):
    result = probe(tmp_path, "create")
    assert result.returncode != 0 and "FileExistsError" in result.stderr
    assert not list(tmp_path.iterdir())


def test_restart_requires_persisted_memory(tmp_path):
    result = probe(tmp_path, "verify")
    assert result.returncode != 0 and "Missing probe database" in result.stderr
