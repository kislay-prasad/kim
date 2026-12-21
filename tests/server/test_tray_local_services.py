"""Exercise the local tray transport without opening a UI or microphone."""

from unittest.mock import Mock

import httpx
import pytest

from ultron import ultron_desktop as desktop


@pytest.mark.parametrize("pin", ["", "8000", "0", "-1", "65536", "bad"])
def test_port_conflict_never_returns_an_unknown_service(monkeypatch, pin):
    monkeypatch.setenv("ULTRON_API_PORT", pin)
    monkeypatch.setattr(desktop, "_port_open", lambda port: True)
    monkeypatch.setattr(desktop, "_is_ultron", lambda port: False)
    with pytest.raises(OSError):
        desktop._api_port()


def test_free_port_after_foreign_service(monkeypatch):
    monkeypatch.delenv("ULTRON_API_PORT", raising=False)
    monkeypatch.setattr(desktop, "_port_open", lambda port: port == 8000)
    monkeypatch.setattr(desktop, "_is_ultron", lambda port: False)
    assert desktop._api_port() == 8001


def test_ready_route_and_response(monkeypatch):
    fastapi = pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain

    app = fastapi.FastAPI()
    app.include_router(ultron_brain.ultron_router)
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        path = "/v1/ultron/ready"
        response = client.get(path)
        assert response.headers["cache-control"] == "no-store"
        assert client.get(path, headers={"host": "external.invalid"}).status_code == 403
        response.raise_for_status()
        get = Mock(return_value=response)
        monkeypatch.setattr(httpx, "get", get)
        assert desktop._is_ultron(8000)
        get.assert_called_once_with(
            "http://127.0.0.1:8000" + path,
            trust_env=False,
            follow_redirects=False,
            timeout=2,
        )


@pytest.mark.parametrize(
    "status,body",
    [
        (200, {"available": True}),
        (200, {"service": "kim-voice", "protocol": "0"}),
        (302, {"service": "kim-voice", "protocol": "1"}),
        (500, {"service": "kim-voice", "protocol": "1"}),
    ],
)
def test_unrecognized_service_is_not_ready(monkeypatch, status, body):
    response = httpx.Response(
        status, json=body, request=httpx.Request("GET", "http://localhost")
    )
    monkeypatch.setattr(httpx, "get", Mock(return_value=response))
    assert not desktop._is_ultron(8000)


def test_failed_boot_never_announces_ready_or_starts_listening(monkeypatch):
    tray = desktop.UltronApp.__new__(desktop.UltronApp)
    tray.s = {"listening": True}
    tray.icon, tray.mouth, tray.ears = Mock(), Mock(), Mock()
    tray.done = tray.services_ready = False
    tray.state = ""
    tray._image = Mock()
    monkeypatch.setattr(desktop, "ensure_services", Mock(side_effect=OSError))
    worker, presence = Mock(), Mock()
    monkeypatch.setattr(desktop.threading, "Thread", worker)
    monkeypatch.setattr(desktop, "report_state", presence)
    tray._boot()
    assert tray.state == "error" and not tray.services_ready and not tray.s["listening"]
    tray.mouth.say.assert_not_called()
    tray.icon.notify.assert_called_once()
    presence.assert_not_called()
    worker.assert_not_called()


def test_open_timeout_never_launches_unverified_hud(monkeypatch):
    worker, launch, browser = Mock(), Mock(), Mock()
    monkeypatch.setattr(desktop.threading, "Thread", worker)
    monkeypatch.setattr(desktop.subprocess, "Popen", launch)
    monkeypatch.setattr(desktop.webbrowser, "open", browser)
    monkeypatch.setattr(desktop.time, "sleep", lambda _: None)
    monkeypatch.setattr(desktop, "_is_hud", lambda _: False)
    desktop.open_hud()
    worker.call_args.kwargs["target"]()
    browser.assert_not_called()
    launch.assert_not_called()


def test_ambient_proxy_never_receives_voice_status_or_event_traffic(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    post, get, worker = Mock(), Mock(), Mock()
    get.return_value.json.return_value = {"events": []}
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(desktop.threading, "Thread", worker)
    monkeypatch.setattr(desktop.time, "sleep", Mock(side_effect=StopIteration))
    desktop.report_state("hearing")
    worker.call_args.kwargs["target"]()
    tray = desktop.UltronApp.__new__(desktop.UltronApp)
    tray.hud_listening = False
    with pytest.raises(StopIteration):
        tray._events()
    for request in (get, post):
        assert request.call_args.kwargs["trust_env"] is False
        assert request.call_args.kwargs["follow_redirects"] is False
    get.return_value.raise_for_status.assert_called_once()


def test_status_failure_discards_event_body(monkeypatch):
    get = Mock()
    get.return_value.raise_for_status.side_effect = httpx.HTTPError("no service")
    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(desktop.time, "sleep", Mock(side_effect=StopIteration))
    tray = desktop.UltronApp.__new__(desktop.UltronApp)
    with pytest.raises(StopIteration):
        tray._events()
    get.return_value.json.assert_not_called()


def test_private_desktop_prevents_second_tray_backend(monkeypatch):
    fastapi = pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from ultron.server import ultron_brain as brain

    app = fastapi.FastAPI()
    app.include_router(brain.ultron_router)
    monkeypatch.setattr(brain, "_DESKTOP_SESSION", "a" * 64)
    monkeypatch.delenv("ULTRON_API_PORT", raising=False)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        response = api.get("/v1/ultron/ready")
        assert response.status_code == 403
        assert response.headers["cache-control"] == "no-store"

        # Starlette can use httpx2, while the tray calls httpx. Carry the
        # actual ASGI response bytes and headers across the transport boundary.
        def tray_response(result):
            return httpx.Response(
                result.status_code,
                headers=dict(result.headers),
                content=result.content,
                request=httpx.Request("GET", str(result.url)),
            )

        monkeypatch.setattr(httpx, "get", Mock(return_value=tray_response(response)))
        probe, launch = Mock(side_effect=lambda port: port == 8000), Mock()
        monkeypatch.setattr(desktop, "_port_open", probe)
        monkeypatch.setattr(desktop.subprocess, "Popen", launch)
        with pytest.raises(OSError, match="running KIM desktop"):
            desktop.ensure_services()
        probe.assert_called_once_with(8000)
        launch.assert_not_called()
        monkeypatch.setattr(brain, "_DESKTOP_SESSION", "")
        httpx.get.return_value = tray_response(api.get("/v1/ultron/ready"))
        assert desktop._api_port() == 8000
