"""Synthetic speech output tests and a silent Windows COM activation check."""

import sys
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from ultron import ultron_desktop as desktop


@pytest.fixture
def speaker(monkeypatch):
    voice = Mock()
    voice.WaitUntilDone.return_value = True
    factory = Mock(return_value=voice)
    client = SimpleNamespace(CreateObject=factory)
    monkeypatch.setitem(sys.modules, "comtypes", SimpleNamespace(client=client))
    monkeypatch.setitem(sys.modules, "comtypes.client", client)
    monkeypatch.setattr(desktop.threading.Thread, "start", lambda _: None)
    monkeypatch.setattr(desktop.time, "sleep", lambda _: None)
    notify = Mock()
    return desktop.Mouth({}, notify), factory, voice, notify


@pytest.mark.parametrize("text", ["வணக்கம் நண்பரே", "नमस्ते दोस्तों", "Hello there"])
def test_unicode_speech_and_echo_filter(speaker, text):
    mouth, _, voice, _ = speaker
    mouth.say("…?!")
    mouth.say(text)
    assert mouth.q.get_nowait() == (0, text) and mouth.q.empty()
    mouth._deliver(text, 0)
    voice.Speak.assert_called_once_with(text, 17)
    assert desktop.is_echo(text, [text])
    assert not desktop.is_echo("stop", [text])


def test_local_activation_recovers_before_first_utterance(speaker):
    mouth, factory, voice, notify = speaker
    factory.side_effect = [OSError("startup"), voice]
    mouth._deliver("<tag>words</tag>", 0)
    assert factory.call_count == 2
    voice.Speak.assert_called_once_with("<tag>words</tag>", 17)
    notify.assert_not_called()


def test_stop_during_activation_prevents_late_audio(speaker, monkeypatch):
    mouth, factory, voice, notify = speaker
    factory.side_effect = [OSError(), voice]
    monkeypatch.setattr(desktop.time, "sleep", lambda _: setattr(mouth, "gen", 1))
    mouth._deliver("discard", 0)
    factory.assert_called_once()
    voice.Speak.assert_not_called()
    notify.assert_not_called()


def test_failure_does_not_repeat_text_or_log_it_and_next_turn_recovers(speaker, caplog):
    mouth, factory, voice, notify = speaker
    voice.WaitUntilDone.side_effect = OSError("private transcript")
    mouth._deliver("private transcript", 0)
    assert voice.Speak.call_args_list == [call("private transcript", 17), call("", 3)]
    assert mouth._sapi is None
    assert "private" not in caplog.text
    notify.assert_called_once_with()
    factory.side_effect = OSError("private")
    mouth._deliver("another", 0)
    notify.assert_called_once_with()
    factory.side_effect = None
    voice.WaitUntilDone.side_effect = None
    mouth._deliver("new turn", 0)
    assert voice.Speak.call_args_list == [
        call("private transcript", 17),
        call("", 3),
        call("new turn", 17),
    ]
    assert not mouth._failed


def test_failure_notice_has_no_transcript():
    app = desktop.UltronApp.__new__(desktop.UltronApp)
    app.icon = Mock()
    app.done = False
    app._speech_failed()
    app.icon.notify.assert_called_once()
    assert "Verify any requested action" in app.icon.notify.call_args.args[0]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows SAPI only")
def test_windows_speech_activation_without_playback():
    import comtypes.client

    voice = comtypes.client.CreateObject("SAPI.SpVoice")
    inventory = voice.GetVoices()
    assert inventory.Count >= 0


@pytest.mark.parametrize("reply", ["Private first. Private second. ", "Private tail"])
def test_interrupt_during_sentence_preparation_cannot_requeue_reply(
    speaker, monkeypatch, reply
):
    mouth, _, _, _ = speaker
    monkeypatch.setitem(sys.modules, "sounddevice", Mock())
    brain = desktop.Brain(mouth)
    response = Mock()
    response.iter_text.return_value = [reply, '\x1e{"type":"chat_complete"}\n']

    monkeypatch.setattr(desktop.httpx, "stream", lambda *a, **kw: nullcontext(response))

    def interrupt(text):
        mouth.stop()
        return text

    monkeypatch.setattr(desktop, "_persona", interrupt)
    brain.ask("question")
    assert mouth.q.empty()
    assert not brain.history
    mouth.say("new turn")
    assert mouth.q.get_nowait() == (mouth.gen, "new turn")


@pytest.mark.parametrize("during", ["submit", "wait"])
def test_worker_purges_interrupted_sapi_even_when_cross_thread_stop_fails(
    speaker, monkeypatch, during
):
    mouth, _, voice, notify = speaker
    monkeypatch.setitem(sys.modules, "sounddevice", Mock())
    purges = []

    def speak(text, flags):
        if flags == 3:
            purges.append(text)
            if len(purges) == 1:
                raise OSError("cross-thread COM failure")
        elif during == "submit":
            mouth.stop()

    def wait(timeout):
        if during == "wait":
            mouth.stop()
        return False

    voice.Speak.side_effect = speak
    voice.WaitUntilDone.side_effect = wait
    mouth._deliver("discard", mouth.gen)
    assert purges == ["", ""]
    notify.assert_not_called()
    voice.Speak.side_effect = None
    voice.WaitUntilDone.side_effect = None
    mouth._deliver("new turn", mouth.gen)
    voice.Speak.assert_called_with("new turn", 17)


@pytest.mark.parametrize(
    ("active", "age", "spoken", "received"),
    [
        (False, 5, False, False),
        (True, 599, True, True),
        (True, 600, False, True),
        (True, -1, False, True),
    ],
)
def test_tray_reminder_rechecks_presence_and_age(
    monkeypatch, active, age, spoken, received
):
    from ultron.server import app_tracker

    app = SimpleNamespace(
        hud_listening=False, mouth=Mock(), icon=Mock(), brain=Mock(tray_epoch="a" * 32)
    )
    event = {
        "kind": "reminder",
        "ts": 1000 - age,
        "text": "stretch",
        "receipt": "token",
    }
    response = Mock()
    response.json.return_value = {
        "events": [event],
        "hud_listening": False,
        "tray_epoch": "a" * 32,
    }
    post = Mock()
    monkeypatch.setattr(desktop.httpx, "get", Mock(return_value=response))
    monkeypatch.setattr(desktop.httpx, "post", post)
    monkeypatch.setattr(app_tracker, "desktop_active", lambda: active)
    monkeypatch.setattr(
        desktop,
        "time",
        SimpleNamespace(time=lambda: 1000, sleep=Mock(side_effect=StopIteration)),
    )
    with pytest.raises(StopIteration):
        desktop.UltronApp._events(app)
    assert app.mouth.say.called is spoken
    assert app.icon.notify.called is received
    assert post.called is received
    if received:
        assert post.call_args.kwargs["json"] == {"receipt": "token"}


def test_output_loss_retires_every_turn_even_when_notice_is_suppressed(
    speaker, monkeypatch
):
    _, factory, _, _ = speaker
    monkeypatch.setitem(sys.modules, "sounddevice", Mock())
    app = desktop.UltronApp()
    app.icon = Mock()
    factory.side_effect = OSError("audio unavailable")
    for gen in (0, 1):
        old = app.brain.conversation_id
        app.conversing = True
        app.mouth._deliver("Preview. Say yes.", gen)
        assert app.brain.conversation_id != old
        assert not app.conversing and app.mouth.gen == gen + 1
        app.mouth.say("stale prompt", generation=gen)
        assert app.mouth.q.empty()
    app.icon.notify.assert_called_once()
    current = app.brain.conversation_id
    app.mouth._deliver("stale prompt", 0)
    assert app.brain.conversation_id == current


@pytest.mark.parametrize("fault", ["stalled", "sleep", "rollback"])
def test_expired_output_purges_preview_and_retires_approval(
    speaker, monkeypatch, fault
):
    mouth, _, voice, notify = speaker
    monkeypatch.setitem(sys.modules, "sounddevice", Mock())
    brain = desktop.Brain(mouth)
    brain.preview_id = "a" * 32
    old = brain.conversation_id
    mouth.retire_turn = lambda: (mouth.stop(), brain.cancel())
    clock = SimpleNamespace(
        monotonic=Mock(return_value=100), time=Mock(return_value=100)
    )
    monkeypatch.setattr(desktop, "time", clock)

    def wait(timeout):
        assert timeout == 100
        if fault == "stalled":
            clock.monotonic.return_value = 190
            return False
        clock.time.return_value = 200 if fault == "sleep" else 90
        return True

    voice.WaitUntilDone.side_effect = wait
    mouth._deliver("Review transfer", mouth.gen)
    assert voice.Speak.call_args_list == [call("Review transfer", 17), call("", 3)]
    assert brain.preview_id is None and brain.conversation_id != old
    notify.assert_called_once_with()
    voice.WaitUntilDone.side_effect = None
    mouth._deliver("New conversation", mouth.gen)
    voice.Speak.assert_called_with("New conversation", 17)
    assert not mouth._failed


def test_tray_guard_survives_dequeue_and_releases_after_cancel(speaker, monkeypatch):
    mouth, _, voice, _ = speaker
    monkeypatch.setitem(sys.modules, "sounddevice", Mock())
    monkeypatch.setattr(sys.modules["comtypes"], "CoInitialize", Mock(), raising=False)
    mouth.say("Interrupted")
    mouth.stop()
    mouth.say("Current")

    def take(*args, **kwargs):
        if mouth.q.empty():
            raise StopIteration
        item = original_get(False)
        assert mouth.speaking
        return item

    original_get = mouth.q.get
    monkeypatch.setattr(mouth.q, "get", take)
    assert mouth.speaking
    with pytest.raises(StopIteration):
        mouth._loop()
    voice.Speak.assert_called_once_with("Current", 17)
    assert not mouth.speaking and mouth.last_spoke > 0
