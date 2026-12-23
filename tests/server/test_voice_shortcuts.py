"""Everyday window, keyboard and PC commands act instead of getting a chat reply."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from kim.server import kim_brain as brain  # noqa: E402
from kim.server import voice_actions, voice_quick  # noqa: E402


@pytest.mark.parametrize(
    "said,keys,app",
    [
        ("new tab", "ctrl+t", ""),
        ("open a new tab in Chrome", "ctrl+t", "Chrome"),
        ("close tab", "ctrl+w", ""),
        ("close this tab.", "ctrl+w", ""),
        ("reopen closed tab", "ctrl+shift+t", ""),
        ("next tab", "ctrl+tab", ""),
        ("previous tab", "ctrl+shift+tab", ""),
        ("go back", "alt+left", ""),
        ("go forward", "alt+right", ""),
        ("refresh the page", "f5", ""),
        ("copy that", "ctrl+c", ""),
        ("paste", "ctrl+v", ""),
        ("cut this", "ctrl+x", ""),
        ("select all", "ctrl+a", ""),
        ("undo", "ctrl+z", ""),
        ("redo", "ctrl+y", ""),
        ("save this file", "ctrl+s", ""),
        ("print this", "ctrl+p", ""),
        ("zoom in", "ctrl+plus", ""),
        ("zoom out", "ctrl+minus", ""),
        ("full screen", "f11", ""),
        ("switch window", "alt+tab", ""),
        ("show desktop", "win+d", ""),
        ("minimise all windows", "win+d", ""),
        ("close this window", "alt+f4", ""),
        ("minimize this window", "minimize", ""),
        ("maximise the window", "maximize", ""),
        ("minimize Chrome", "minimize", "Chrome"),
    ],
)
def test_shortcuts(said, keys, app):
    expected = {"keys": keys, **({"app": app} if app else {})}
    assert voice_actions.parse(said) == ("desktop_keys", expected)


@pytest.mark.parametrize(
    "said", ["save my goal", "copy the report to Documents", "go back to sleep"]
)
def test_longer_sentences_are_not_shortcuts(said):
    assert voice_actions.parse(said) is None


@pytest.fixture
def heard(monkeypatch):
    calls = []

    def tool(conv, name, args, said=""):
        calls.append((name, args))
        return "ok"

    monkeypatch.setattr(brain, "_run_tool", tool)
    monkeypatch.setattr(brain, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(brain.voice_actions, "active_app", lambda: "Notepad")
    brain._DRAFTS.clear()
    return calls


@pytest.mark.parametrize(
    "said,name,args",
    [
        ("close tab", "desktop_keys", {"keys": "ctrl+w", "app": "Notepad"}),
        ("Hey Kim, new tab", "desktop_keys", {"keys": "ctrl+t", "app": "Notepad"}),
        ("shut down the computer", "power", {"action": "shut down"}),
        ("restart my laptop", "power", {"action": "restart"}),
        ("put the PC to sleep", "power", {"action": "sleep"}),
        ("sleep the computer", "power", {"action": "sleep"}),
        ("set volume to fifty percent", "media_control",
         {"action": "set_volume", "level": 50}),
        ("set brightness to seventy", "set_brightness", {"level": 70}),
    ],
)  # fmt: skip
def test_spoken_command_reaches_its_tool(heard, said, name, args):
    brain._instant("s", said)
    assert heard == [(name, args)]


@pytest.mark.parametrize("said", ["what's my battery", "how much storage is left"])
def test_battery_and_storage_are_read_from_the_pc(monkeypatch, heard, said):
    monkeypatch.setattr(brain, "_run_tool", lambda *a: heard.append(a[1]) or "x")
    brain._instant("s", said)
    assert heard == ["system_status"]


@pytest.mark.parametrize(
    "said,url",
    [
        ("open chrome and search for cricket scores",
         "google.com/search?q=cricket+scores"),
        ("open YouTube and search for lo-fi music",
         "youtube.com/results?search_query=lo-fi+music"),
        ("play despacito on YouTube",
         "youtube.com/results?search_query=despacito"),
    ],
)  # fmt: skip
def test_searches_open_the_results(said, url):
    calls = []
    voice_quick.run("s", said, lambda *a: calls.append(a[:2]) or "ok")
    assert calls == [("open_website", {"url_or_search": url})]


@pytest.mark.parametrize(
    "said,name",
    [
        ("open downloads", "downloads"),
        ("open my Documents folder", "documents"),
        ("open the pictures folder", "pictures"),
        ("open wifi settings", "wifi settings"),
        ("open Bluetooth settings", "bluetooth settings"),
    ],
)
def test_folders_and_settings_pages_are_known(said, name):
    from kim.server import pc_control, windows_apps

    assert windows_apps.requested(said) == name
    assert name in pc_control._ALIASES
