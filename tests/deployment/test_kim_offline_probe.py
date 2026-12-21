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


def test_packaged_backup_survives_restart_and_preserves_current_file(tmp_path):
    profile = tmp_path / "test profile"
    result = probe(profile, "create")
    assert result.returncode == 0, result.stderr
    docs = profile / "Documents"
    current = docs / "Notebook" / "sample.txt"
    restored = docs / "Notebook restored 1" / "sample.txt"
    assert current.read_bytes() == b"current" and not restored.exists()
    result = probe(profile, "verify")
    assert result.returncode == 0, result.stderr
    assert restored.read_bytes() == b"original" and current.read_bytes() == b"current"


def test_packaged_probe_rejects_changed_backup(tmp_path):
    profile = tmp_path / "test profile"
    result = probe(profile, "create")
    assert result.returncode == 0, result.stderr
    docs = profile / "Documents"
    (copy,) = (docs / "KIM Backups").glob("*/sample.txt")
    copy.write_bytes(b"modified")
    result = probe(profile, "verify")
    assert result.returncode != 0 and "Unexpected response" in result.stderr
    assert not (docs / "Notebook restored 1").exists()


def test_probe_detects_even_caught_connection_attempt(tmp_path):
    # Use the real audit event, without connecting or opening a socket.
    program = """
import asyncio, runpy, sys
from pathlib import Path
scope = runpy.run_path(sys.argv[1])
check = scope['check']
original = scope['check_webview']
async def intercepted(token):
    try:
        sys.audit('socket.connect', None, ('127.0.0.1', 1))
    except RuntimeError:
        pass
    await original(token)
check.__globals__['check_webview'] = intercepted
with asyncio.Runner() as runner:
    check(Path(sys.argv[2]), 'create', runner)
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", program, str(PROBE), str(tmp_path / "profile")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode != 0
    assert "Network attempted during offline probe" in result.stderr
