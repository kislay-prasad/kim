"""Simulated PortAudio, model and tray events. No microphone or model downloads."""

import json
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from ultron import ultron_desktop as desktop


@pytest.fixture
def tray(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop, "SETTINGS", tmp_path / "settings.json")
    app = desktop.UltronApp.__new__(desktop.UltronApp)
    app.s = desktop.load_settings()
    app.hud_listening = app.conversing = app.done = False
    app.mouth = MagicMock()
    app.brain = MagicMock()
    app.icon = MagicMock()
    app.ears = desktop.Ears(app)
    app.set_state = MagicMock()
    return app


@pytest.mark.parametrize("delay", ["capture", "recognition", "verification"])
def test_incomplete_or_late_input_cannot_approve(tray, monkeypatch, delay):
    tray.s.update(listening=True, pause_s=-1)
    tray.mouth.echo.return_value = False
    clock = [1.0]
    monkeypatch.setattr(desktop, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    def read(_):
        if delay == "capture":
            clock[0] += 20
        return np.full((desktop.CHUNK, 1), 30000, dtype=np.int16), False

    def transcribe(*args, **kwargs):
        assert delay != "capture"
        if delay == "recognition":
            clock[0] += 15
        return [SimpleNamespace(text="confirm")], None

    def owner(_):
        if delay == "verification":
            clock[0] += 16
        return True

    monkeypatch.setattr(desktop.voice_id, "is_owner", owner)
    stream = SimpleNamespace(read=read)
    tray.ears._hear(stream, SimpleNamespace(transcribe=transcribe), [], 0, False)
    tray.brain.ask.assert_not_called()
    tray.brain.cancel.assert_called_once()
    tray.icon.notify.assert_called_once()
    assert not tray.s["listening"]


def test_mic_requires_session_consent_even_with_legacy_preferences(tray):
    assert not tray.ears.active()
    desktop.SETTINGS.write_text('{"listening": true, "mic": "headset"}')
    assert desktop.load_settings()["listening"] is False
    assert desktop.load_settings()["mic"] == "headset"
    tray.set_listening(True)
    desktop.save_settings(tray.s)
    assert tray.s["listening"]
    assert json.loads(desktop.SETTINGS.read_text())["listening"] is False
    tray.set_listening(False)
    tray.brain.cancel.assert_called_once()
    tray.mouth.stop.assert_called_once()


def test_inactive_tray_opens_no_device_or_models(tray, monkeypatch):
    device = MagicMock()
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    tray.ears._models = MagicMock()
    tray.ears.restart.wait = lambda timeout: setattr(tray, "done", True)
    tray.ears.run()
    tray.ears._models.assert_not_called()
    device.InputStream.assert_not_called()


@pytest.mark.parametrize("reason", ["muted", "hud", "quit", "device"])
def test_capture_context_exits_after_interruption(tray, monkeypatch, reason):
    tray.set_listening(True)
    device = MagicMock()
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    monkeypatch.setattr(desktop, "pick_mic", lambda _: 0)
    stream = device.InputStream.return_value
    tray.ears._models = MagicMock(return_value=(MagicMock(), MagicMock()))
    wake = MagicMock()
    tray.ears.is_wake = wake

    def read(size):
        if reason == "muted":
            tray.set_listening(False)
        elif reason == "hud":
            tray.hud_listening = True
        elif reason == "quit":
            tray.done = True
        else:
            tray.ears.restart.set()
        return np.full((size, 1), 30000, dtype=np.int16), False

    def close(*args):
        tray.done = True
        return False

    stream.__enter__.return_value.read.side_effect = read
    stream.__exit__.side_effect = close
    tray.ears.run()
    assert device.InputStream.call_args.kwargs["device"] == 0
    stream.__exit__.assert_called_once_with(None, None, None)
    stream.__enter__.return_value.read.assert_called_once()
    wake.assert_not_called()
    tray.brain.ask.assert_not_called()


@pytest.fixture
def snapshots(monkeypatch, tmp_path):
    monkeypatch.delenv("ULTRON_DESKTOP_STT", raising=False)
    for name in ("tiny.en", "base.en"):
        folder = tmp_path / name
        folder.mkdir()
        for asset in ("tokenizer.json", "model.bin", "config.json"):
            (folder / asset).write_bytes(b"fixture")
    model = MagicMock()
    lookup = MagicMock(side_effect=lambda name, **kwargs: str(tmp_path / name))
    device = MagicMock()
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    monkeypatch.setitem(
        sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=model)
    )
    monkeypatch.setitem(
        sys.modules, "faster_whisper.utils", SimpleNamespace(download_model=lookup)
    )
    return model, lookup, device


@pytest.mark.parametrize("name", ["tiny.en", "base.en"])
@pytest.mark.parametrize("asset", ["tokenizer.json", "model.bin", "config.json"])
def test_partial_cache_pauses_before_loading_either_model(
    tray, snapshots, tmp_path, name, asset
):
    model, lookup, device = snapshots
    (tmp_path / name / asset).unlink()
    tray.set_listening(True)
    tray.ears.restart.wait = lambda timeout: setattr(tray, "done", True)
    tray.ears.run()
    assert not tray.s["listening"]
    assert lookup.called
    assert all(c.kwargs["local_files_only"] for c in lookup.call_args_list)
    model.assert_not_called()
    device.InputStream.assert_not_called()
    tray.icon.notify.assert_called_once()


def test_configured_local_directory_skips_speech_lookup(
    tray, snapshots, tmp_path, monkeypatch
):
    model, lookup, _ = snapshots
    monkeypatch.setenv("ULTRON_DESKTOP_STT", str(tmp_path / "base.en"))
    tray.ears._models()
    lookup.assert_called_once_with("tiny.en", local_files_only=True)
    assert model.call_args.args == (str(tmp_path / "base.en"),)


def test_remote_speech_path_is_rejected(tray, snapshots, monkeypatch):
    model, lookup, _ = snapshots
    monkeypatch.setenv("ULTRON_DESKTOP_STT", "//host/share")
    with pytest.raises(ValueError):
        tray.ears._models()
    lookup.assert_called_once_with("tiny.en", local_files_only=True)
    model.assert_not_called()


def test_models_are_cache_only_and_missing_assets_keep_device_closed(tray, snapshots):
    model, lookup, device = snapshots
    tray.ears._models()
    assert [c.args for c in lookup.call_args_list] == [("tiny.en",), ("base.en",)]
    assert all(c.kwargs["local_files_only"] for c in lookup.call_args_list)
    assert model.call_count == 2
    assert all(c.kwargs["local_files_only"] for c in model.call_args_list)
    model.side_effect = OSError("no model")
    tray.set_listening(True)
    tray.ears.restart.wait = lambda timeout: setattr(tray, "done", True)
    tray.ears.run()
    assert not tray.s["listening"]
    tray.icon.notify.assert_called_once()
    device.InputStream.assert_not_called()


@pytest.mark.parametrize("phrase", ["Hey Kim, stop listening.", "Turn off the mic"])
def test_voice_pause_is_local_and_cancels_session(tray, monkeypatch, phrase):
    tray.s.update(listening=True, pause_s=-1)
    stream = MagicMock()
    stream.read.return_value = np.full((100, 1), 1000, dtype=np.int16), False
    stt = MagicMock()
    stt.transcribe.return_value = ([SimpleNamespace(text=phrase)], None)
    monkeypatch.setattr(desktop.voice_id, "is_owner", lambda _: True)
    tray.ears._hear(stream, stt, [], 0, wake_word=True)
    assert not tray.s["listening"]
    tray.brain.cancel.assert_called_once()
    tray.brain.ask.assert_not_called()


def test_hud_takeover_during_transcription_drops_result(tray, monkeypatch):
    tray.s.update(listening=True, pause_s=-1)
    stream = MagicMock()
    stream.read.return_value = np.full((100, 1), 1000, dtype=np.int16), False

    def transcribe(*args, **kwargs):
        tray.hud_listening = True
        return [SimpleNamespace(text="learn my voice")], None

    owner = MagicMock()
    monkeypatch.setattr(desktop.voice_id, "is_owner", owner)
    tray.ears._hear(stream, SimpleNamespace(transcribe=transcribe), [], 0, True)
    owner.assert_not_called()
    tray.brain.ask.assert_not_called()


@pytest.fixture
def devices(monkeypatch):
    backend = MagicMock()
    backend.default.device = (0, 0)
    backend.query_hostapis.return_value = [{"name": "MME"}, {"name": "WASAPI"}]
    inventory = [
        {"name": "Laptop", "max_input_channels": 1, "hostapi": 0},
        {"name": "USB Headset", "max_input_channels": 1, "hostapi": 0},
        {"name": "USB Headset", "max_input_channels": 1, "hostapi": 1},
        {"name": "Stereo Mix", "max_input_channels": 1, "hostapi": 0},
        {"name": "Speaker", "max_input_channels": 0, "hostapi": 0},
    ]
    backend.query_devices.side_effect = lambda i=None: (
        inventory if i is None else inventory[i]
    )
    monkeypatch.setitem(sys.modules, "sounddevice", backend)
    return backend, inventory


def test_input_selection_requires_unique_exact_physical_name(devices):
    backend, inventory = devices
    assert desktop.list_mics() == ["Laptop", "USB Headset"]
    assert desktop.pick_mic("usb headset") == 1
    assert desktop.pick_mic("") == 0
    for unavailable in ("USB", "Headset", "Other", "Stereo Mix", "Speaker"):
        assert desktop.pick_mic(unavailable) is None
    inventory.append(dict(inventory[1], name="usb headset"))
    assert desktop.pick_mic("USB Headset") is None
    assert desktop.list_mics() == ["Laptop"]
    for index in (None, -1, 3, 4):
        backend.default.device = (index, 0)
        assert desktop.pick_mic("") is None


@pytest.mark.parametrize(
    "reason", ["removed", "no MME", "inventory", "switched", "open"]
)
def test_lost_input_pauses_and_cancels_instead_of_using_default(
    tray, devices, monkeypatch, reason, caplog
):
    backend, inventory = devices
    tray.s.update(mic="USB Headset", listening=True)
    tray.ears._models = MagicMock(return_value=(MagicMock(), MagicMock()))
    tray.ears.restart.wait = lambda timeout: setattr(tray, "done", True)
    monkeypatch.setattr(desktop.time, "sleep", lambda _: None)
    stream = backend.InputStream.return_value
    if reason == "removed":
        inventory[1]["name"] = "USB Headset Plus"
    elif reason == "no MME":
        backend.query_hostapis.return_value = []
    elif reason == "inventory":
        backend.query_devices.side_effect = OSError("private microphone name")
        assert desktop.list_mics() == []
    elif reason == "switched":

        def replace():
            inventory[1]["name"] = "Other"
            return stream

        stream.__enter__.side_effect = replace
    else:
        backend.InputStream.side_effect = OSError("private microphone name")
    tray.ears.run()
    assert not tray.s["listening"]
    tray.icon.notify.assert_called_once()
    tray.brain.cancel.assert_called_once()
    tray.mouth.stop.assert_called_once()
    tray.brain.ask.assert_not_called()
    stream.read.assert_not_called()
    if reason in {"switched", "open"}:
        assert backend.InputStream.call_count == 1
        assert backend.InputStream.call_args.kwargs["device"] == 1
        if reason == "switched":
            stream.__exit__.assert_called_once()
    else:
        backend.InputStream.assert_not_called()
    assert "private microphone name" not in caplog.text


def test_changing_input_requires_fresh_listening_consent(tray):
    tray.set_listening(True)
    tray._set_mic("Desk microphone")(None, None)
    assert not tray.s["listening"]
    tray.brain.cancel.assert_called_once()
    assert desktop.load_settings()["mic"] == "Desk microphone"


def test_audio_driver_failure_cannot_block_stop(tray, devices, caplog):
    backend, _ = devices
    backend.stop.side_effect = OSError("private device")
    tray.mouth = desktop.Mouth.__new__(desktop.Mouth)
    tray.mouth.gen = 1
    tray.mouth._sapi = MagicMock()
    tray.set_listening(False)
    assert tray.mouth.gen == 2
    tray.mouth._sapi.Speak.assert_called_once_with("", 3)
    tray.brain.cancel.assert_called_once()
    assert "private device" not in caplog.text


@pytest.mark.parametrize("role", ["wake", "dictation"])
@pytest.mark.parametrize("lazy", [False, True])
def test_recognition_failure_reloads_only_after_new_consent(
    tray, devices, monkeypatch, caplog, role, lazy
):
    backend, _ = devices
    tray.s.update(mic="USB Headset", listening=True, pause_s=-1)
    tray.mouth.speaking = False
    tray.mouth.last_spoke = 0
    monkeypatch.setattr(desktop.voice_id, "is_owner", lambda _: True)
    monkeypatch.setattr(desktop.time, "sleep", lambda _: None)
    stream = backend.InputStream.return_value
    stream.__enter__.return_value.read.return_value = (
        np.full((desktop.CHUNK, 1), 30000, dtype=np.int16),
        False,
    )
    wake, stt, new_wake, new_stt = (MagicMock() for _ in range(4))
    new_wake.transcribe.return_value = ([SimpleNamespace(text="Hey Kim")], None)
    new_stt.transcribe.return_value = ([SimpleNamespace(text="stop listening")], None)
    wake.transcribe.return_value = new_wake.transcribe.return_value

    def partial():
        yield SimpleNamespace(text="yes")
        raise RuntimeError("private audio details")

    failed = wake if role == "wake" else stt
    if lazy:
        failed.transcribe.return_value = (partial(), None)
    else:
        failed.transcribe.side_effect = RuntimeError("private audio details")
    tray.ears._models = MagicMock(side_effect=[(wake, stt), (new_wake, new_stt)])

    def paused(timeout):
        assert not tray.s["listening"]
        tray.brain.ask.assert_not_called()
        if stream.__exit__.call_count == 1:
            tray.brain.cancel.assert_called_once()
            tray.ears._models.assert_called_once()
            backend._terminate.assert_not_called()
            backend._initialize.assert_not_called()
            assert role in tray.icon.notify.call_args.args[0].lower()
            tray.set_listening(True)
        else:
            tray.done = True

    tray.ears.restart.wait = paused
    tray.ears.run()
    assert tray.ears._models.call_count == 2
    assert stream.__exit__.call_count == 2
    new_stt.transcribe.assert_called_once()
    assert tray.brain.cancel.call_count == 2
    assert "private audio details" not in caplog.text + str(tray.icon.notify.call_args)
    assert not tray.s["listening"]


def test_hud_takeover_retires_tray_session_once(tray, monkeypatch):
    tray.conversing = True
    tray.s["listening"] = True
    replies = []
    for active in (True, True, False):
        response = MagicMock()
        response.json.return_value = {
            "hud_listening": active,
            "events": [],
            "tray_epoch": None if active else "a" * 32,
        }
        replies.append(response)
    monkeypatch.setattr(desktop.httpx, "get", MagicMock(side_effect=replies))
    monkeypatch.setattr(
        desktop.time, "sleep", MagicMock(side_effect=[None, None, StopIteration])
    )
    with pytest.raises(StopIteration):
        tray._events()
    tray.mouth.stop.assert_called_once()
    tray.brain.cancel.assert_called_once()
    assert not tray.conversing and not tray.hud_listening
    assert tray.ears.restart.is_set()
    assert tray.s["listening"]


@pytest.mark.parametrize("owner", [True, False])
def test_verified_wake_interrupts_even_before_first_audio(tray, monkeypatch, owner):
    tray.s["listening"] = True
    tray.conversing = True
    tray.mouth.speaking = False
    tray.mouth.last_spoke = desktop.time.time()
    tray.ears._reply_thread = MagicMock()
    tray.ears._reply_thread.is_alive.return_value = True

    def finish_during_detection(*_):
        tray.ears._reply_thread.is_alive.return_value = False
        return True

    tray.ears.is_wake = MagicMock(side_effect=finish_during_detection)
    monkeypatch.setattr(desktop.voice_id, "is_owner", lambda _: owner)
    stream = MagicMock()
    burst = np.full((desktop.CHUNK, 1), 30000, dtype=np.int16)
    stream.read.side_effect = [(burst, False)] * 20 + [StopIteration]
    tray.ears._hear = MagicMock()
    with pytest.raises(StopIteration):
        tray.ears._loop(stream, None, None)
    tray.ears.is_wake.assert_called_once()
    assert tray.brain.cancel.call_count == int(owner)
    assert tray.mouth.stop.call_count == int(owner)
    assert tray.ears._hear.call_count == int(owner)


def test_quit_cancels_tray_before_services_stop(tray, monkeypatch):
    def stop():
        tray.brain.cancel.assert_called_once()
        tray.mouth.stop.assert_called_once()
        tray.brain.cancel.return_value.join.assert_called_once_with(timeout=3)
        assert not tray.conversing and tray.done

    tray.conversing = True
    monkeypatch.setattr(desktop, "stop_services", stop)
    tray.quit(tray.icon, None)
    tray.icon.stop.assert_called_once()


def test_delayed_worker_keeps_capture_identity_across_hud_restart(tray, monkeypatch):
    tray.s.update(listening=True, pause_s=-1)
    tray.mouth.echo.return_value = False
    tray.mouth.gen = 10
    tray.brain = desktop.Brain(tray.mouth)
    stream = MagicMock()
    stream.read.return_value = np.full((100, 1), 1000, dtype=np.int16), False
    stt = MagicMock()
    stt.transcribe.return_value = ([SimpleNamespace(text="yes")], None)
    monkeypatch.setattr(desktop.voice_id, "is_owner", lambda _: True)
    thread = MagicMock()
    monkeypatch.setattr(desktop.threading, "Thread", thread)
    send = MagicMock()
    monkeypatch.setattr(desktop.httpx, "stream", send)
    tray.ears._hear(stream, stt, [], 0, wake_word=False)
    thread.return_value.start.assert_called_once()
    respond = thread.call_args.kwargs["target"]
    tray.brain.reset_session()
    assert tray.ears.active()
    respond()
    send.assert_not_called()
    tray.mouth.say.assert_not_called()


@pytest.mark.parametrize(
    "when,heard,submitted,cancelled",
    [
        ("tail", "yes", False, False),
        ("tail", "confirm", False, False),
        ("tail", "no", False, True),
        ("tail", "stop", False, True),
        ("during", "send it", False, False),
        ("playing", "do it", False, False),
        ("clean", "yes", True, False),
    ],
)
def test_followup_playback_guard_uses_capture_time(
    tray, monkeypatch, when, heard, submitted, cancelled
):
    tray.s.update(listening=True, pause_s=-1)
    tray.mouth.speaking = False
    tray.conversing = True
    tray.mouth.last_spoke = 99.8 if when == "tail" else 97
    tray.mouth.echo.return_value = False
    clock = [100.0]
    monkeypatch.setattr(desktop.time, "time", lambda: clock[0])
    monkeypatch.setattr(desktop.voice_id, "is_owner", lambda _: True)

    def decode(*args, **kwargs):
        clock[0] += 5
        if when == "during":
            tray.mouth.last_spoke = 103
        if when == "playing":
            tray.mouth.speaking = True
        return [SimpleNamespace(text=heard)], None

    stt = SimpleNamespace(transcribe=decode)
    burst = np.full((desktop.CHUNK, 1), 30000, dtype=np.int16)
    stream = MagicMock()
    stream.read.side_effect = [(burst, False)] * 2 + [StopIteration]
    with pytest.raises(StopIteration):
        tray.ears._loop(stream, None, stt)
    if submitted:
        tray.ears._reply_thread.join(timeout=2)
        assert tray.brain.ask.call_args.args == (heard,)
    assert tray.brain.ask.call_count == int(submitted)
    assert tray.brain.cancel.call_count == int(cancelled)


@pytest.mark.parametrize("stage", ["idle", "wake", "follow"])
def test_overflow_discards_audio_and_retires_pending_approval(tray, stage):
    tray.s["listening"] = True
    tray.mouth.speaking = False
    tray.conversing = stage == "follow"
    tray.mouth.last_spoke = desktop.time.time() - 2
    burst = np.full((desktop.CHUNK, 1), 30000, dtype=np.int16)
    stream, wake, stt = MagicMock(), MagicMock(), MagicMock()
    stream.read.side_effect = [(burst, False)] * int(stage != "idle") + [(burst, True)]
    tray.ears._loop(stream, wake, stt)
    assert tray.ears.restart.is_set()
    tray.brain.cancel.assert_called_once()
    wake.transcribe.assert_not_called()
    stt.transcribe.assert_not_called()
    tray.brain.ask.assert_not_called()


@pytest.mark.parametrize("problem", ["missed", "malformed", "offline"])
def test_tray_requires_fresh_handoff_after_gap(tray, monkeypatch, problem):
    tray.brain.tray_epoch = "a" * 32
    tray.s["listening"] = tray.conversing = True
    restored = MagicMock()
    restored.json.return_value = {"hud_listening": False, "tray_epoch": "b" * 32}
    broken = MagicMock()
    broken.json.return_value = {"hud_listening": False}
    replies = {"missed": [], "malformed": [broken], "offline": [OSError()]}[problem]
    replies.append(restored)
    monkeypatch.setattr(desktop.httpx, "get", MagicMock(side_effect=replies))
    states = []

    def wait(seconds):
        states.append((seconds, tray.hud_listening))
        if len(states) == len(replies):
            raise StopIteration

    monkeypatch.setattr(desktop.time, "sleep", wait)
    with pytest.raises(StopIteration):
        tray._events()
    assert states == ([(4, True)] if problem != "missed" else []) + [(4, False)]
    tray.mouth.stop.assert_called_once()
    tray.brain.cancel.assert_called_once()
    assert tray.brain.tray_epoch == "b" * 32 and tray.ears.restart.is_set()
