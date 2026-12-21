import numpy as np

from ultron import voice_id


def test_features_and_pass_through_when_off(tmp_path, monkeypatch):
    one_second = np.random.default_rng(0).normal(0, 0.1, 16000).astype(np.float32)
    assert voice_id.fbank(one_second).shape == (98, 80)
    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "none.npy")
    voice_id._owner.cache_clear()
    assert voice_id.is_owner(one_second)  # nobody enrolled: everyone gets through
    voice_id._owner.cache_clear()


def test_model_download_rejects_wrong_file(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_id, "DIR", tmp_path)
    monkeypatch.setattr(voice_id, "MODEL", tmp_path / "m.onnx")
    junk = type("R", (), {"content": b"junk", "raise_for_status": lambda self: None})
    monkeypatch.setattr("httpx.get", lambda *a, **k: junk())
    assert not voice_id.ensure_model()
    assert not voice_id.MODEL.exists() and not list(tmp_path.iterdir())


def test_voice_routes_and_forget_command(tmp_path, monkeypatch):
    import pytest

    pytest.importorskip("faster_whisper")  # the voice extra; CI's base install lacks it
    import io
    import wave

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    monkeypatch.setattr("ultron.server.ultron_safety.DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(voice_id, "ensure_model", lambda: True)
    monkeypatch.setattr(
        voice_id, "enroll", lambda clips: np.save(voice_id.PRINT, [1.0])
    )
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    assert c.get("/v1/ultron/voice").json() == {
        "enrolled": False,
        "lines": voice_id.LINES,
    }

    def wav(secs):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
            w.writeframes(b"\0\0" * int(16000 * secs))
        return buf.getvalue()

    short = {f"clip{i}": (f"{i}.wav", wav(0.5)) for i in range(3)}
    assert c.post("/v1/ultron/voice", files=short).status_code == 400
    good = {f"clip{i}": (f"{i}.wav", wav(2)) for i in range(3)}
    assert c.post("/v1/ultron/voice", files=good).json() == {"enrolled": True}
    assert (
        c.post(
            "/v1/ultron/voice", files=good, headers={"Origin": "http://evil.com"}
        ).status_code
        == 403
    )
    assert "answer any voice" in ultron_brain._instant("t", "Ultron, forget my voice.")
    assert voice_id.PRINT.exists()
    assert (
        "answer any voice"
        in ultron_brain.reply("t", [{"role": "user", "content": "yes"}])[0]
    )
    assert not voice_id.PRINT.exists()
    assert "nothing to forget" in ultron_brain._instant("t", "forget my voice")
    assert "voice setup" in ultron_brain._instant("t", "Ultron, learn my voice.")


def test_voice_check_takes_raw_pcm(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    voice_id._owner.cache_clear()
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1")
    pcm = np.zeros(48000 * 2, np.int16).tobytes()  # 2 s at 48 kHz
    url = "/v1/ultron/voice/check?rate=48000"
    assert c.post(url, content=pcm).json() == {"owner": True, "score": None}
    monkeypatch.setattr(voice_id, "active", lambda: True)
    got = []
    monkeypatch.setattr(voice_id, "score", lambda clip: got.append(len(clip)) or 0.1)
    assert c.post(url, content=pcm).json()["owner"] is False
    assert got == [32000]  # resampled to 16 kHz
    voice_id._owner.cache_clear()


def test_voice_check_stops_reading_when_upload_exceeds_limit(monkeypatch):
    import asyncio

    import pytest
    from fastapi import HTTPException
    from starlette.datastructures import Headers

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "active", lambda: True)

    class OversizedRequest:
        headers = Headers({"host": "127.0.0.1"})

        async def stream(self):
            # One chunk already exceeds the 30-second limit at 8 kHz.
            yield b"\\0" * (8000 * 2 * 30 + 1)
            raise AssertionError("The endpoint continued reading an oversized body")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(ultron_brain.ultron_voice_check(OversizedRequest(), rate=8000))

    assert exc_info.value.status_code == 413


def test_enrolled_voice_requires_a_positive_match(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    voice_id.PRINT.touch()
    audio = np.zeros(16000, dtype=np.float32)
    monkeypatch.setattr(voice_id, "score", lambda _: None)
    assert not voice_id.is_owner(audio)

    def broken(_):
        raise RuntimeError("unavailable")

    monkeypatch.setattr(voice_id, "score", broken)
    assert not voice_id.is_owner(audio)
    monkeypatch.setattr(voice_id, "score", lambda _: voice_id.THRESHOLD)
    assert voice_id.is_owner(audio)


def test_voice_reset_requires_current_approval(tmp_path, monkeypatch):
    import pytest

    pytest.importorskip("fastapi")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    monkeypatch.setattr(voice_id, "embed", lambda x: x)
    monkeypatch.setattr("ultron.server.ultron_safety.DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    client = TestClient(app, base_url="http://127.0.0.1")

    def say(text):
        return ultron_brain.reply("reset", [{"role": "user", "content": text}])

    voice_id.enroll([np.array([1.0, 0.0])])
    assert client.delete("/v1/ultron/voice").status_code == 410
    assert say("reset my voice")[1]
    assert "cancelled" in say("cancel")[0]
    assert voice_id.PRINT.exists()
    assert say("Hey Kim, forget my voice")[1]
    voice_id.enroll([np.array([0.0, 1.0, 0.0])])
    assert "changed" in say("yes")[0]
    assert voice_id.PRINT.exists()
    assert say("delete my voice")[1]
    assert "deleted" in say("yes")[0]
    assert not voice_id.PRINT.exists()


def test_failed_enrollment_keeps_previous_print(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setattr(voice_id, "PRINT", tmp_path / "owner.npy")
    monkeypatch.setattr(voice_id, "embed", lambda x: x)
    voice_id.enroll([np.array([1.0, 0.0])])
    before = voice_id.PRINT.read_bytes()

    def fail_write(*args):
        raise OSError("write failed")

    monkeypatch.setattr(np, "save", fail_write)
    with pytest.raises(OSError):
        voice_id.enroll([np.array([0.0, 1.0])])
    assert voice_id.PRINT.read_bytes() == before
    assert list(tmp_path.iterdir()) == [voice_id.PRINT]
