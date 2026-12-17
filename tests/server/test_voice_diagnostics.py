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
