"""Diagnostics exercise the local HTTP path with synthetic Ollama responses."""

from unittest.mock import Mock

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import ultron_brain, voice_diagnostics  # noqa: E402


@pytest.mark.parametrize(
    "address",
    [
        "https://example.invalid",
        "http://localhost.example.invalid",
        "http://localhost:8000/path",
        "http://username@localhost",
        "file:///audio",
        "http://127.0.0.1:bad",
    ],
)
def test_never_probe_external_service(monkeypatch, address):
    probe = Mock()
    monkeypatch.setattr(httpx, "get", probe)
    assert "loopback" in voice_diagnostics.report(address, "test")["chat"]
    probe.assert_not_called()


def test_transcript_uses_only_model_list(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "never disclose")
    monkeypatch.setattr(ultron_brain, "LOCAL_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(ultron_brain, "LOCAL_MODEL", "demo")
    probe = Mock(
        return_value=httpx.Response(
            200,
            json={"models": [{"name": "demo:latest"}]},
            request=httpx.Request("GET", "http://localhost"),
        )
    )
    monkeypatch.setattr(httpx, "get", probe)
    monkeypatch.setattr(
        ultron_brain, "_chat_stream", lambda *a: pytest.fail("unexpected cloud call")
    )
    text, pending = ultron_brain.reply(
        "test",
        [{"role": "user", "content": "Hey Kim, run diagnostics."}],
        local_only=False,
    )
    assert "selected chat model" in text and not pending
    assert "never disclose" not in text
    probe.assert_called_once_with(
        "http://127.0.0.1:11434/api/tags",
        timeout=2,
        follow_redirects=False,
        trust_env=False,
    )


def test_failure_is_local_and_retry_recovers(monkeypatch):
    monkeypatch.setattr(ultron_brain, "LOCAL_URL", "http://localhost:11434")
    probe = Mock(
        side_effect=[
            httpx.TimeoutException("private data"),
            httpx.Response(
                200,
                json={"models": []},
                request=httpx.Request("GET", "http://localhost"),
            ),
        ]
    )
    monkeypatch.setattr(httpx, "get", probe)
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    with TestClient(app, base_url="http://localhost") as client:
        url = "/v1/ultron/diagnostics"
        assert (
            client.get(url, headers={"Origin": "https://example.invalid"}).status_code
            == 403
        )
        response = client.get(url)
        assert response.headers["cache-control"] == "no-store"
        assert "private data" not in response.text
        assert "retry" in response.json()["chat"]
        assert "Install" in client.get(url).json()["chat"]


@pytest.mark.parametrize(
    "state,command,expected",
    [
        ((0, False, None), "Hey Kim, am I online?", "no connection"),
        ((1, True, 4), "check my Wi-Fi connection", "without internet"),
        ((2, True, None), "diagnose my internet", "limited internet"),
        ((3, True, 1), "why is my wifi slow?", "Weak signal"),
        ((3, False, None), "check network", "not Wi-Fi"),
    ],
)
def test_connection_status_uses_existing_windows_data_only(
    monkeypatch, tmp_path, state, command, expected
):
    from ultron.server import assistant_tools, ultron_safety

    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "status.db")
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(voice_diagnostics, "_connection", lambda: state)

    def fail(*args, **kwargs):
        pytest.fail("unexpected external request")

    for fn in ("_local", "_prefetch", "_chat_stream"):
        monkeypatch.setattr(ultron_brain, fn, fail)
    monkeypatch.setattr(httpx, "get", fail)
    answer, pending = ultron_brain.reply(
        "status", [{"role": "user", "content": command}], local_only=False
    )
    assert not pending and expected in answer
    assert expected not in str(ultron_safety.recent_actions())


def test_status_does_not_guess_when_windows_fails(monkeypatch):
    monkeypatch.setattr(
        voice_diagnostics, "_connection", Mock(side_effect=OSError("private"))
    )
    result = voice_diagnostics.connectivity()
    assert "unavailable" in result and "private" not in result


def test_windows_connectivity_projection():
    import sys

    if sys.platform != "win32":
        pytest.skip("Requires Windows desktop extra")
    from winrt.windows.networking.connectivity import NetworkInformation

    assert callable(NetworkInformation.get_internet_connection_profile)


@pytest.mark.parametrize(
    "level,timeout,command,expected",
    [
        (0, True, "Check my DNS", "Reconnect"),
        (1, True, "Hey Kim, check my DNS.", "logged a DNS timeout"),
        (2, True, "Is DNS down?", "sign-in"),
        (3, False, "Check D N S timeouts", "does not confirm"),
        (3, True, "Diagnose DNS", "last five minutes"),
        (4, False, "Is my DNS working?", "unknown"),
    ],
)
def test_dns_voice_uses_only_local_evidence(
    monkeypatch, tmp_path, level, timeout, command, expected
):
    import socket

    from ultron.server import assistant_tools, ultron_safety

    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "dns.db")
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(voice_diagnostics, "_connection", lambda: (level, True, 3))
    history = Mock(return_value=timeout)
    monkeypatch.setattr(voice_diagnostics, "_recent_dns_timeout", history)

    def fail(*args, **kwargs):
        pytest.fail("unexpected network or model request")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    monkeypatch.setattr(socket.socket, "connect", fail)
    for fn in ("_local", "_prefetch", "_chat_stream"):
        monkeypatch.setattr(ultron_brain, fn, fail)
    answer, draft = ultron_brain.reply(
        "dns", [{"role": "user", "content": command}], local_only=False
    )
    assert expected in answer and not draft
    assert expected not in str(ultron_safety.recent_actions())
    assert history.call_count == int(level in (1, 3))


def test_dns_history_requires_direct_request_and_allowed_mode(monkeypatch):
    from ultron.server import assistant_tools, voice_modes

    history = Mock()
    monkeypatch.setattr(voice_diagnostics, "_recent_dns_timeout", history)
    monkeypatch.setattr(voice_diagnostics, "_connection", lambda: (3, True, 4))
    assistant_tools.run("local_connectivity", {"dns": True}, "check network")
    assert not voice_diagnostics.dns_requested("check DNS for private.example")
    voice_modes.command("dns-restricted", "companion mode")
    try:
        assert (
            ultron_brain._personal_command("dns-restricted", "check DNS")
            == voice_modes.DENIED
        )
    finally:
        voice_modes.command("dns-restricted", "standard mode")
    history.assert_not_called()


def test_dns_access_denied_is_not_a_clean_result(monkeypatch):
    monkeypatch.setattr(voice_diagnostics, "_connection", lambda: (3, False, None))
    monkeypatch.setattr(
        voice_diagnostics,
        "_recent_dns_timeout",
        Mock(side_effect=PermissionError("private hostname")),
    )
    result = voice_diagnostics.dns_status()
    assert "unavailable" in result and "private" not in result


@pytest.mark.parametrize("error", [0, 259, 5, 1460])
def test_dns_event_handles_and_errors(monkeypatch, error):
    import ctypes

    api = Mock()
    api.EvtQuery.return_value = 123

    def read(cursor, limit, event, timeout, flags, count):
        assert (cursor, limit, timeout, flags) == (123, 1, 500, 0)
        if error:
            return False
        event._obj.value = 456
        count._obj.value = 1
        return True

    api.EvtNext.side_effect = read
    monkeypatch.setattr(ctypes, "WinDLL", Mock(return_value=api), raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: error, raising=False)
    monkeypatch.setattr(ctypes, "WinError", OSError, raising=False)
    if error in (5, 1460):
        with pytest.raises(OSError):
            voice_diagnostics._recent_dns_timeout()
    else:
        assert voice_diagnostics._recent_dns_timeout() is (error == 0)
    _, channel, query, flags = api.EvtQuery.call_args.args
    assert channel == "System" and flags == 0x201
    assert "EventID=1014" in query and "300000" in query
    api.EvtRender.assert_not_called()
    assert api.EvtClose.call_count == (1 if error else 2)
    assert api.EvtClose.call_args.args == (123,)


def test_windows_dns_event_filter():
    import sys

    if sys.platform != "win32":
        pytest.skip("Requires Windows Event Log")
    assert isinstance(voice_diagnostics._recent_dns_timeout(), bool)


def test_unsupported_dns_lookup_never_reaches_chat_or_history(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("unexpected diagnostic or model request")

    monkeypatch.setattr(voice_diagnostics, "_connection", fail)
    monkeypatch.setattr(voice_diagnostics, "_recent_dns_timeout", fail)
    for fn in ("_local", "_prefetch", "_chat_stream"):
        monkeypatch.setattr(ultron_brain, fn, fail)
    answer, draft = ultron_brain.reply(
        "dns-target",
        [{"role": "user", "content": "Check DNS for private.example"}],
        local_only=False,
    )
    assert not draft and "locally" in answer and "private" not in answer


def test_voice_model_diagnostics_rechecks_without_loading_or_disclosing(
    monkeypatch, tmp_path
):
    import sys
    from types import SimpleNamespace

    def fail(*args, **kwargs):
        pytest.fail("unexpected model, network, or device access")

    for fn in ("_local", "_prefetch", "_chat_stream"):
        monkeypatch.setattr(ultron_brain, fn, fail)
    monkeypatch.setattr(httpx, "get", fail)
    monkeypatch.setitem(
        sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=fail)
    )
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=fail))
    monkeypatch.setenv("ULTRON_DESKTOP_STT", str(tmp_path / "private"))
    for name in ("tiny.en", "private", "base"):
        folder = tmp_path / name
        folder.mkdir()
        for asset in ("config.json", "tokenizer.json", "model.bin"):
            (folder / asset).write_bytes(b"fixture")
    lookup = Mock(side_effect=lambda key, **kw: str(tmp_path / key))
    monkeypatch.setitem(
        sys.modules, "faster_whisper.utils", SimpleNamespace(download_model=lookup)
    )

    def ask(command):
        answer, pending = ultron_brain.reply(
            "readiness", [{"role": "user", "content": command}], local_only=False
        )
        assert not pending and "private" not in answer and str(tmp_path) not in answer
        return answer

    tokenizer = tmp_path / "private" / "tokenizer.json"
    tokenizer.unlink()
    answer = ask("Hey Kim, check my voice models.")
    assert "tray dictation" in answer and "wake word" not in answer
    assert "Nothing was downloaded" in answer
    tokenizer.write_bytes(b"fixture")
    assert "files are present" in ask("Check Whisper models")
    assert [c.args[0] for c in lookup.call_args_list] == ["tiny.en", "base"] * 2
    assert all(c.kwargs == {"local_files_only": True} for c in lookup.call_args_list)
    lookup.side_effect = OSError("private cache path")
    answer = ask("Diagnose speech models")
    assert "wake word" in answer and "recording transcription" in answer
    assert "tray dictation" not in answer


def test_missing_whisper_dependency_explains_repair(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "faster_whisper.utils", None)
    assert "Repair the speech installation" in voice_diagnostics.speech_models()
