"""Approval path with synthetic clipboard and editor, plus a Windows edit control."""

import ctypes
import sys
from unittest.mock import Mock

import pytest

pytest.importorskip("fastapi")
from ultron.server import (  # noqa: E402
    app_tracker,
    assistant_tools,
    clipboard_history,
    clipboard_paste,
    ultron_brain,
    ultron_safety,
    voice_clipboard,
    voice_highlight,
    voice_modes,
)


@pytest.fixture
def editor(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "voice.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_STOPPED", {})
    monkeypatch.setattr(voice_modes, "_sessions", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(ultron_brain, "_WINDOWS", True)
    monkeypatch.setattr(
        ultron_brain, "_local", lambda *_: pytest.fail("Unexpected inference")
    )
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
    monkeypatch.setattr(voice_highlight, "_active", lambda: (1, 2))
    monkeypatch.setattr(voice_clipboard, "_sequence", lambda: 55)
    read = Mock()
    monkeypatch.setattr(voice_clipboard, "_read", read)
    target = clipboard_paste.Target((1, 2), 3, (4, 5), 1.0)
    focus = Mock(return_value=target)
    insert = Mock(return_value=True)
    monkeypatch.setattr(clipboard_paste, "_empty_target", focus)
    monkeypatch.setattr(clipboard_paste, "_insert", insert)

    def say(text):
        return ultron_brain.reply("paste-test", [{"role": "user", "content": text}])

    for text in ["Blue bicycle", "fixture@example.org"]:
        read.return_value = text
        assert say("Save my clipboard")[1]
        assert "Saved" in say("yes")[0]
    read.side_effect = AssertionError("Do not read live clipboard during paste")
    yield say, focus, insert
    clipboard_history.clear("paste-test")


def review(say):
    assert say("Paste what I copied before the address")[1]
    prompt, pending = say("yes")
    assert pending and "Blue bicycle" in prompt and "Notepad" in prompt
    assert "Blue bicycle" not in str(ultron_brain._DRAFTS)


def test_paste_requires_both_reviews_and_keeps_audit_private(editor):
    say, focus, insert = editor
    assert say("Paste what I copied before the address")[1]
    say("cancel")
    focus.assert_not_called()
    review(say)
    insert.assert_not_called()
    assert say("confirm") == ("Verified the pasted text in Notepad.", False)
    insert.assert_called_once_with(focus.return_value, "Blue bicycle")
    assert not ultron_brain._DRAFTS
    log = str(ultron_safety.recent_actions())
    assert "approved:paste_clipboard" in log and "Blue bicycle" not in log


@pytest.mark.parametrize(
    "reason",
    [
        "cancel",
        "yes",
        "target",
        "timeout",
        "lock",
        "disabled",
        "mode",
        "expired",
        "stop",
        "cleared",
        "late_stop",
        "sleep",
    ],
)
def test_paste_denial(editor, monkeypatch, reason):
    say, focus, insert = editor
    review(say)
    if reason == "target":
        focus.return_value = clipboard_paste.Target((1, 2), 4, (4, 5), 1.0)
    elif reason == "timeout":
        focus.side_effect = OSError
    elif reason == "lock":
        monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
    elif reason == "disabled":
        monkeypatch.setenv("ULTRON_DISABLE_DESKTOP_CONTROL", "yes")
    elif reason == "mode":
        voice_modes.command("paste-test", "companion mode")
    elif reason == "expired":
        ultron_brain._DRAFTS["paste-test"]["expires"] = 0
    elif reason == "stop":
        ultron_brain.stop_session("paste-test")
    elif reason == "cleared":
        clipboard_history.clear("paste-test")
    elif reason == "sleep":
        from types import SimpleNamespace

        clock = clipboard_history.time
        monkeypatch.setattr(
            clipboard_history,
            "time",
            SimpleNamespace(monotonic=clock.monotonic, time=lambda: clock.time() + 600),
        )
    elif reason == "late_stop":
        focus.side_effect = lambda: (
            ultron_brain.stop_session("paste-test") or focus.return_value
        )
    say(reason if reason in {"cancel", "yes"} else "confirm")
    insert.assert_not_called()
    assert "paste-test" not in ultron_brain._DRAFTS


@pytest.mark.parametrize("error", [True, False])
def test_unknown_paste_outcome_never_retries(editor, error):
    say, _, insert = editor
    review(say)
    if error:
        insert.side_effect = OSError
    else:
        insert.return_value = False
    assert "Could not verify" in say("confirm")[0]
    insert.assert_called_once()
    assert not ultron_brain._DRAFTS


@pytest.mark.skipif(
    sys.platform != "win32", reason="Requires a native Windows edit control"
)
@pytest.mark.parametrize("limit", [None, 4])
def test_hidden_windows_editor_round_trip(monkeypatch, limit):
    from ctypes import wintypes

    user = ctypes.WinDLL("user32")
    user.CreateWindowExW.restype = wintypes.HWND
    # A single-line EDIT without horizontal scrolling clips at its pixel width.
    # Use a multiline editor like Notepad, then enforce truncation explicitly.
    style = 0x80000000 | 0x0004 | 0x0040 | 0x0080
    handle = user.CreateWindowExW(
        0, "EDIT", "", style, 0, 0, 640, 160, None, None, None, None
    )
    assert handle
    try:
        target = clipboard_paste.Target((handle, 1), handle, (1,), 1.0)
        monkeypatch.setattr(clipboard_paste, "_focus", lambda: target)
        assert clipboard_paste._empty_target() == target
        if limit:
            clipboard_paste._message(handle, 0xC5, limit)  # EM_SETLIMITTEXT
        verified = clipboard_paste._insert(target, "Native editor")
        actual = ctypes.create_unicode_buffer(64)
        user.GetWindowTextW(wintypes.HWND(handle), actual, len(actual))
        assert actual.value == "Native editor"[:limit]
        assert verified is (limit is None)
        with pytest.raises(ValueError):
            clipboard_paste._empty_target()
    finally:
        user.DestroyWindow(wintypes.HWND(handle))


@pytest.mark.parametrize("reply", ["changed", "short", "timeout", "success"])
def test_paste_verification_reads_actual_control_text(monkeypatch, reply):
    target = clipboard_paste.Target((1, 2), 3, (4,), 1.0)
    monkeypatch.setattr(clipboard_paste, "_focus", lambda: target)
    calls = []

    def message(handle, msg, length, address):
        assert handle == 3
        calls.append(msg)
        if msg == 0xC2:
            assert ctypes.wstring_at(address) == "Hello"
            return 1
        if reply == "timeout":
            raise OSError
        value = ctypes.create_unicode_buffer("World" if reply == "changed" else "Hello")
        ctypes.memmove(address, ctypes.addressof(value), ctypes.sizeof(value))
        return 1 if reply == "short" else 5

    monkeypatch.setattr(clipboard_paste, "_message", message)
    if reply == "timeout":
        with pytest.raises(OSError):
            clipboard_paste._insert(target, "Hello")
    else:
        assert clipboard_paste._insert(target, "Hello") is (reply == "success")
    assert calls == [0xC2, 0xD]
