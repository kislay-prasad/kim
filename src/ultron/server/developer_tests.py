"""Run a bounded, flat Python unittest snapshot in an offline disposable container."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from contextlib import closing
from typing import Any

from ultron.server import voice_files as files
from ultron.server import voice_modes

_IMAGE = (
    "python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)
_GUARD = re.compile(r"run (?:local |python )?(?:unit ?tests?|tests?)\b", re.I)
_COMMAND = re.compile(_GUARD.pattern + r" (?:beside|for) file " + files._NUMBER, re.I)
_BUSY = threading.Lock()
_UNAVAILABLE = (
    "Could not verify the isolated test run. Check local Docker, the pinned "
    "Python image and the sandbox-docker extra. No host fallback."
)


def requested(text: str) -> bool:
    return bool(_GUARD.match(text))


def _sources(entry: files.File) -> tuple[files.File, ...]:
    directory = entry.path.parent
    if directory.parent == files._HOME or not files._safe(directory):
        raise ValueError
    entries = []
    with os.scandir(directory) as children:
        for i, child in enumerate(children):
            if i >= 256:
                raise ValueError
            if not child.name.lower().endswith(".py"):
                continue
            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,63}\.py", child.name):
                raise ValueError
            item = files.inspect_file(directory / child.name)
            if not item or item.version[2] > 65536 or len(entries) >= 10:
                raise ValueError
            entries.append(item)
    if entry not in entries or not any(e.path.name.startswith("test") for e in entries):
        raise ValueError
    return tuple(sorted(entries, key=lambda e: e.path.name))


def prepare(session: str, text: str) -> str | dict[str, Any]:
    match = _COMMAND.fullmatch(text)
    entry = files.lookup(session, files._number(match[1])) if match else None
    if not entry or entry.path.suffix != ".py":
        return "Choose a Python file, then say run tests beside file one."
    try:
        sources = _sources(entry)
    except (OSError, ValueError):
        return "Choose a project subfolder with tests and up to ten Python files."
    names = ", ".join(e.path.name for e in sources)
    return {
        "action": "local_files",
        "args": {"entry": entry, "sources": sources},
        "confirm": (
            f"Run Python unittest in local Docker beside {entry.label}? "
            f"Copy and execute only this folder’s Python files: {names}. "
            "No network, mounts, installs or subfolders. Say yes or cancel."
        ),
    }


def _archive(entries: tuple[files.File, ...]) -> bytes:
    contents = {}
    for entry in entries:
        raw = files._checked_text(entry)
        contents[entry.path.name] = raw.decode("utf8")
    return json.dumps(contents).encode("ascii") + b"\n"


# Docker archive upload requires a writable root on some runtimes. Pass a
# single JSON line through stdin instead. Only the container writes files.
_COPY = """
import json, sys
for name, source in json.loads(sys.stdin.buffer.readline(4000000)).items():
    with open(name, 'xb') as output:
        output.write(source.encode('utf8'))
"""


def _copy(api: Any, box_id: str, payload: bytes, stop: threading.Event) -> bool:
    task = api.exec_create(
        box_id,
        ["/usr/local/bin/python", "-I", "-S", "-B", "-c", _COPY],
        stdin=True,
        workdir="/tmp",
    )["Id"]
    with closing(api.exec_start(task, socket=True)) as channel:
        transport = getattr(channel, "_sock", channel)
        transport.sendall(payload)
        deadline = time.monotonic() + 5
        while not stop.wait(0.05) and time.monotonic() < deadline:
            status = api.exec_inspect(task)
            if not status["Running"]:
                return status["ExitCode"] == 0
    return False


def _result(code: int, output: bytes) -> str:
    counts = re.findall(rb"(?m)^Ran (\d{1,6}) tests? in ", output)
    if len(counts) != 1 or not int(counts[0]):
        return "Could not verify a nonempty unittest result. Check test discovery."
    total = int(counts[0])
    if code == 0 and output.rstrip().endswith(b"\nOK"):
        return f"Runner reported {total} passing test{'s' if total > 1 else ''}."
    if code == 0:
        return "Runner exited successfully. Check for skipped or expected failures."
    if b"ModuleNotFoundError:" in output:
        hint = "Check imports. Only standard library and selected files are available."
    elif b"AssertionError" in output:
        hint = "An assertion failed. Compare the expected and actual values."
    elif b"SyntaxError:" in output:
        hint = "Check the reported syntax and Python 3.12 compatibility."
    else:
        hint = "Check the test setup and dependencies."
    return f"Unittest reported a failure. Tests run: {total}. {hint}"


def _run(client: Any, payload: bytes, stop: threading.Event) -> str:
    image = client.images.get(_IMAGE)
    box = client.containers.create(
        image.id,
        command=["sleep", "30"],
        network_mode="none",
        read_only=True,
        cap_drop=["ALL"],
        security_opt=["no-new-privileges:true"],
        user="65534:65534",
        mem_limit="256m",
        memswap_limit="256m",
        pids_limit=32,
        nano_cpus=1_000_000_000,
        tmpfs={"/tmp": "rw,nosuid,nodev,noexec,size=16m,mode=1777"},
        use_config_proxy=False,
        auto_remove=True,
    )
    finished = threading.Event()

    def cancel_if_stopped() -> None:
        while not finished.wait(0.1):
            if stop.is_set():
                try:
                    box.kill()
                except Exception:
                    # The sandbox also expires after 30 seconds.
                    return
                return

    watcher = threading.Thread(target=cancel_if_stopped, daemon=True)
    try:
        box.start()
        watcher.start()
        if stop.is_set() or not _copy(client.api, box.id, payload, stop):
            return "Stopped or could not copy the approved snapshot."
        if stop.is_set():
            return "Stopped before testing."
        task = client.api.exec_create(
            box.id,
            [
                "/usr/local/bin/python",
                "-I",
                "-S",
                "-B",
                "-m",
                "unittest",
                "discover",
                "-s",
                "/tmp",
            ],
            workdir="/tmp",
        )["Id"]
        output = bytearray()
        for chunk in client.api.exec_start(task, stream=True):
            if stop.is_set() or len(output) + len(chunk) > 65536:
                return "Test output stopped or exceeded the local limit."
            output.extend(chunk)
        status = client.api.exec_inspect(task)
        if status["Running"] or status["ExitCode"] is None:
            return _UNAVAILABLE
        return _result(status["ExitCode"], bytes(output))
    finally:
        finished.set()
        if watcher.is_alive():
            watcher.join(1)
        box.remove(force=True)


def execute(args: dict[str, Any]) -> str:
    stop = args["stop"]
    if not _BUSY.acquire(blocking=False):
        return "Another isolated test run is active."
    try:
        if stop.is_set() or _sources(args["entry"]) != args["sources"]:
            return "Stopped or project changed. Review again."
        payload = _archive(args["sources"])
        if stop.is_set() or not voice_modes.allows(args["session"], "local_files"):
            return "Stopped or permission changed."
        import docker

        endpoint = (
            "npipe:////./pipe/docker_engine"
            if os.name == "nt"
            else "unix:///var/run/docker.sock"
        )
        with closing(docker.DockerClient(base_url=endpoint, timeout=10)) as client:
            return _run(client, payload, stop)
    except Exception:
        # Docker errors can contain source details. Never dispatch a host process.
        return _UNAVAILABLE
    finally:
        _BUSY.release()
