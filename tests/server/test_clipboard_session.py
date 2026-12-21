"""Approved bounded collection with simulated Windows clipboard events."""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("fastapi")
from ultron.server import (  # noqa: E402
    app_tracker,
    assistant_tools,
    clipboard_history,
    clipboard_paste,
    clipboard_session,
    ultron_brain,
    ultron_safety,
    voice_clipboard,
    voice_modes,
)

START = "Start clipboard history in Notepad"


@pytest.fixture
def collection(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "voice.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_STOPPED", {})
    monkeypatch.setattr(ultron_brain, "_WINDOWS", True)
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(ultron_brain, "_local", lambda *_: pytest.fail("inference"))
    monkeypatch.setattr(clipboard_session, "_active", None)
    monkeypatch.setattr(voice_modes, "_sessions", {})
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
    focus = Mock(return_value=clipboard_paste.Target((1, 22), 3, (4,), 1.0))
    monkeypatch.setattr(clipboard_paste, "_focus", focus)
    sequence = Mock(return_value=10)
    monkeypatch.setattr(voice_clipboard, "_sequence", sequence)
    read = Mock(return_value="Blue bicycle")
    monkeypatch.setattr(voice_clipboard, "_read", read)
    worker = Mock()
    monkeypatch.setattr(
        clipboard_session,
        "threading",
        SimpleNamespace(Thread=worker, Event=threading.Event),
    )

    def say(command):
        return ultron_brain.reply("collect", [{"role": "user", "content": command}])

    def run():
        kwargs = worker.call_args.kwargs
        event = kwargs["args"][3]
        event_limit = iter(range(15))
        event.wait = Mock(
            side_effect=lambda _: event.is_set() or next(event_limit, None) is None
        )
        kwargs["target"](*kwargs["args"])

    yield SimpleNamespace(
        say=say, worker=worker, run=run, read=read, focus=focus, sequence=sequence
    )
    clipboard_session.end("collect")
    clipboard_history.clear("collect")


def approve(c):
    prompt, pending = c.say(START)
    assert pending and "confirm" in prompt and "five" in prompt
    assert "Started" in c.say("confirm")[0]
    c.worker.return_value.start.assert_called_once()
    assert "active" in c.say("Is clipboard history on?")[0]


def test_collect_new_copies_only_and_approved_recall(collection):
    c = collection
    approve(c)
    c.read.assert_not_called()
    c.sequence.side_effect = [10, 11, 11, 12, 12, 13, 13, 14, 14, 15, 15]
    c.read.side_effect = [
        "Blue bicycle",
        "demo@example.org",
        "green grass",
        "red hat",
        "blue roof",
    ]
    c.run()
    assert [call.args[0] for call in c.read.call_args_list] == [11, 12, 13, 14, 15]
    assert all(call.kwargs["owner_pid"] == 22 for call in c.read.call_args_list)
    assert "off" in c.say("Check clipboard history")[0]
    assert c.say("read what I copied before the address")[1]
    assert "Blue bicycle" in c.say("yes")[0]
    assert "bicycle" not in str(ultron_safety.recent_actions()).lower()
    assert not assistant_tools.memory_facts()


@pytest.mark.parametrize(
    "reason", ["cancel", "yes", "focus", "lock", "mode", "startup"]
)
def test_no_collection_without_current_approval(collection, reason, monkeypatch):
    c = collection
    assert c.say(START)[1]
    if reason == "focus":
        c.focus.return_value = None
    if reason == "lock":
        monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
    if reason == "mode":
        voice_modes.command("collect", "companion mode")
    if reason == "startup":
        c.worker.return_value.start.side_effect = RuntimeError
    assert (
        "Started" not in c.say(reason if reason in {"yes", "cancel"} else "confirm")[0]
    )
    assert clipboard_session._active is None
    c.read.assert_not_called()


@pytest.mark.parametrize(
    "reason",
    [
        "stop",
        "session",
        "mode",
        "lock",
        "focus",
        "expired",
        "rollback",
        "clear",
        "disabled",
    ],
)
def test_cancel_before_next_copy(collection, reason, monkeypatch):
    c = collection
    approve(c)
    c.sequence.return_value = 11
    if reason == "stop":
        assert not clipboard_session.end("other")
        assert "off" in c.say("stop clipboard history")[0]
    if reason == "session":
        ultron_brain.stop_session("collect")
    if reason == "mode":
        c.say("companion mode")
        c.say("standard mode")
    if reason == "lock":
        monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
    if reason == "focus":
        c.focus.side_effect = ValueError
    if reason == "disabled":
        monkeypatch.setenv("ULTRON_DISABLE_DESKTOP_CONTROL", "yes")
    if reason == "clear":
        assert c.say("clear clipboard history")[1]
        assert "Cleared" in c.say("yes")[0]
    if reason in {"expired", "rollback"}:
        _, _, _, _, start, wall = c.worker.call_args.kwargs["args"]
        monkeypatch.setattr(
            clipboard_session,
            "time",
            SimpleNamespace(
                monotonic=lambda: start,
                time=lambda: wall + (60 if reason == "expired" else -1),
            ),
        )
    c.run()
    c.read.assert_not_called()
    assert clipboard_session._active is None


@pytest.mark.parametrize("reason", ["secret", "protected", "replaced", "stop", "lock"])
def test_no_save_on_late_denial_and_recovery(collection, reason, monkeypatch):
    c = collection
    approve(c)
    c.sequence.return_value = 11

    def read(*args, **kwargs):
        if reason == "secret":
            return "OTP 123456"
        if reason == "protected":
            raise ValueError
        if reason == "replaced":
            c.sequence.return_value = 12
        if reason == "stop":
            clipboard_session.end("collect")
        if reason == "lock":
            monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
        return "Blue bicycle"

    c.read.side_effect = read
    c.run()
    assert "collect" not in clipboard_history._entries
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: True)
    c.worker.reset_mock()
    approve(c)
    clipboard_session.end("collect")
    c.run()


@pytest.mark.parametrize("pid,allowed", [(23, True), (22, False)])
def test_wrong_owner_or_lost_permission_never_reads_bytes(monkeypatch, pid, allowed):
    api = Mock()
    api.user32.IsClipboardFormatAvailable.return_value = False
    monkeypatch.setattr(voice_clipboard.ctypes, "windll", api, raising=False)
    monkeypatch.setattr(voice_clipboard, "_sequence", lambda: 11)
    monkeypatch.setattr(voice_clipboard, "_check_owner", lambda _: pid)
    with pytest.raises(ValueError):
        voice_clipboard._read(11, owner_pid=22, permitted=lambda: allowed)
    api.user32.GetClipboardData.assert_not_called()
    api.user32.CloseClipboard.assert_called_once()


def test_worker_cannot_commit_a_read_after_session_stop(collection, monkeypatch):
    c = collection
    reading, resume = threading.Event(), threading.Event()
    workers = []

    def factory(**kwargs):
        workers.append(threading.Thread(**kwargs))
        return workers[-1]

    def read(*args, **kwargs):
        reading.set()
        resume.wait(5)
        return "Blue bicycle"

    monkeypatch.setattr(clipboard_session.threading, "Thread", factory)
    c.read.side_effect = read
    assert c.say(START)[1]
    assert "Started" in c.say("confirm")[0]
    c.sequence.return_value = 11
    try:
        assert reading.wait(4)
        ultron_brain.stop_session("collect")
    finally:
        resume.set()
        workers[0].join(3)
    assert not workers[0].is_alive()
    assert "collect" not in clipboard_history._entries
    assert clipboard_session._active is None


def test_expiry_during_target_verification(collection):
    c = collection
    assert c.say(START)[1]
    draft = ultron_brain._DRAFTS["collect"]
    # The authorization is checked before start, then the target is sampled.
    # Use a simulated clock to cross that deadline inside the target check.
    from unittest.mock import patch

    with patch.object(clipboard_session, "time") as clock:
        clock.monotonic.return_value = draft["expires"] + 1
        assert "Started" not in c.say("confirm")[0]
    c.worker.assert_not_called()
