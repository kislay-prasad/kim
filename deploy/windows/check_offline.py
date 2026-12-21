"""Exercise synthetic transcripts in two successive unpacked Python processes."""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys
from pathlib import Path


async def check_webview(token: str) -> None:
    import httpx
    from fastapi import FastAPI

    from ultron.server import ultron_brain

    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1",
        trust_env=False,
        follow_redirects=False,
    ) as client:
        headers = {"origin": "http://tauri.localhost"}
        path = "/v1/ultron/stop"
        body = {"conversation_id": "webview-probe"}
        for source in (headers, {}, {"origin": "http://localhost:5173"}):
            denied = await client.post(path, headers=source, json=body)
            if denied.status_code != 403:
                raise SystemExit("Uncredentialed voice request was not refused")
        headers["x-kim-voice-session"] = token
        response = await client.post(path, headers=headers, json=body)
        if response.status_code != 200 or response.json() != {"stopped": True}:
            raise SystemExit("WebView session probe failed")
        print("Offline WebView session check passed")


def check(profile: Path, phase: str, runner: asyncio.Runner) -> None:
    if phase == "create":
        profile.mkdir()
    elif not (profile / "ultron.db").is_file():
        raise SystemExit("Missing probe database")
    os.environ["OPENJARVIS_HOME"] = str(profile)

    attempts = []

    def deny_network(event: str, args: tuple) -> None:
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            attempts.append(event)
            raise RuntimeError("Unexpected network access")

    sys.addaudithook(deny_network)
    token = secrets.token_hex(32)
    os.environ["KIM_DESKTOP_VOICE_TOKEN"] = token
    from ultron.server import assistant_tools, ultron_brain, ultron_safety, voice_files

    if "KIM_DESKTOP_VOICE_TOKEN" in os.environ:
        raise SystemExit("Unexpected inherited WebView credential")
    runner.run(check_webview(token))
    if ultron_safety.DB_PATH != profile / "ultron.db":
        raise SystemExit("Probe profile was ignored")

    def say(command: str, expected: str, pending: bool = False) -> None:
        text, waiting = ultron_brain.reply(
            "installer-probe", [{"role": "user", "content": command}], local_only=True
        )
        if waiting is not pending or expected not in text:
            raise SystemExit(f"Unexpected response to {command}")

    fact = "I prefer jasmine tea"
    if phase == "create":
        for answer in ("cancel", "yes"):
            say(f"Hey Kim, remember that {fact}", fact, pending=True)
            if assistant_tools.memory_facts():
                raise SystemExit("Memory changed before approval")
            if answer == "cancel":
                say(answer, "cancelled")
                if assistant_tools.memory_facts():
                    raise SystemExit("Cancelled memory persisted")
            else:
                say(answer, "Remembered")
    else:
        say("What do you remember about me?", fact)
    if assistant_tools.memory_facts() != [fact]:
        raise SystemExit("Expected exactly one approved memory")
    actions = ultron_safety.recent_actions()
    if sum(row["tool"] == "approved:remember" for row in actions) != 1:
        raise SystemExit("Missing or duplicate memory approval")
    if "jasmine" in str(actions).lower():
        raise SystemExit("Private content in action log")
    # Direct every document operation into this disposable test profile.
    voice_files._HOME = profile
    docs = profile / "Documents"
    current = docs / "Notebook" / "sample.txt"
    restored = docs / "Notebook restored 1"
    if phase == "create":
        current.parent.mkdir(parents=True)
        current.write_bytes(b"original")
        say("Back up folder Notebook in Documents", "Nothing overwritten", pending=True)
        if (docs / "KIM Backups").exists():
            raise SystemExit("Backup created before approval")
        say("yes", "Verified backup 1")
        current.write_bytes(b"current")
    else:
        say("Inspect backup one", "sample.txt")
        for answer in ("cancel", "yes"):
            say("Restore backup one", "Notebook restored 1", pending=True)
            if restored.exists():
                raise SystemExit("Restore created before approval")
            if answer == "cancel":
                say(answer, "cancelled")
                if restored.exists():
                    raise SystemExit("Cancelled restore created files")
            else:
                say(answer, "Verified restored copy")
        if (restored / "sample.txt").read_bytes() != b"original":
            raise SystemExit("Restored content differs")
        say("Restore backup one", "Destination already exists")
    if current.read_bytes() != b"current":
        raise SystemExit("Source file changed")
    if "notebook" in str(ultron_safety.recent_actions()).lower():
        raise SystemExit("Backup name in action log")
    if attempts:
        raise SystemExit("Network attempted during offline probe")
    print(f"Offline backup {phase} passed with source edit preserved")
    print(f"Offline memory {phase} passed with one redacted approval")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("create", "verify"))
    parser.add_argument("profile", type=Path)
    options = parser.parse_args()
    # On Windows the event loop builds its wakeup pipe via socketpair over
    # loopback. Initialize only stdlib infrastructure before the deny-all
    # audit hook. All KIM imports and requests run under the same guard.
    with asyncio.Runner() as runner:
        check(options.profile.resolve(), options.phase, runner)
