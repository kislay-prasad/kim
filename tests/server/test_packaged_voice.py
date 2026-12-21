"""In-process Windows WebView requests with a synthetic launch credential."""

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import ultron_brain as brain  # noqa: E402


@pytest.mark.parametrize(
    "case",
    [
        "current",
        "missing",
        "stale",
        "peer",
        "origin",
        "host",
        "policy",
        "pin",
        "no_child",
    ],
)
def test_desktop_origin_requires_current_owned_backend(monkeypatch, case):
    app = fastapi.FastAPI()
    app.include_router(brain.ultron_router)
    monkeypatch.setattr(brain, "_STOPPED", {})
    monkeypatch.setattr(
        brain, "_DESKTOP_SESSION", "" if case == "no_child" else "a" * 64
    )
    monkeypatch.setattr(brain, "_ALLOWED_ORIGINS", {"http://localhost:5173"})
    monkeypatch.delenv("ULTRON_ALLOWED_ORIGINS", raising=False)
    monkeypatch.setattr(brain, "_HUD_PORT", "5174" if case == "pin" else "")
    if case == "policy":
        monkeypatch.setenv("ULTRON_ALLOWED_ORIGINS", "http://localhost:5173")
    headers = {"origin": "http://tauri.localhost", "x-kim-voice-session": "a" * 64}
    if case == "missing":
        headers.pop("x-kim-voice-session")
    if case == "stale":
        headers["x-kim-voice-session"] = "b" * 64
    if case == "origin":
        headers["origin"] += ".invalid"
    if case == "host":
        headers["host"] = "foreign.invalid"
    peer = "192.0.2.1" if case == "peer" else "127.0.0.1"
    with TestClient(app, base_url="http://127.0.0.1", client=(peer, 12345)) as api:
        result = api.post(
            "/v1/ultron/stop", headers=headers, json={"conversation_id": "desktop"}
        )
        assert result.status_code == (200 if case == "current" else 403)
        assert ("desktop" in brain._STOPPED) == (case == "current")
        assert "a" * 64 not in result.text
        if case == "current":
            monkeypatch.setattr(brain, "_DESKTOP_SESSION", "c" * 64)
            assert api.get("/v1/ultron/actions", headers=headers).status_code == 403


@pytest.mark.parametrize(
    "origins",
    [
        [],
        ["http://localhost:5173"],
        ["http://127.0.0.1:5174"],
        ["http://tauri.localhost", "http://localhost:5173"],
    ],
)
@pytest.mark.parametrize("credential", [True, False])
def test_packaged_policy_cannot_be_selected_by_caller(monkeypatch, origins, credential):
    app = fastapi.FastAPI()
    app.include_router(brain.ultron_router)
    monkeypatch.setattr(brain, "_STOPPED", {})
    monkeypatch.setattr(brain, "_DESKTOP_SESSION", "a" * 64)
    headers = [("origin", origin) for origin in origins]
    if credential:
        headers.append(("x-kim-voice-session", "a" * 64))
    with TestClient(
        app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345)
    ) as api:
        denied = api.post(
            "/v1/ultron/stop", headers=headers, json={"conversation_id": "pending"}
        )
        assert denied.status_code == 403
        assert api.get("/v1/ultron/actions", headers=headers).status_code == 403
        assert not brain._STOPPED
        good = [("origin", brain._DESKTOP_ORIGIN), ("x-kim-voice-session", "a" * 64)]
        path = "/v1/ultron/ready"
        assert api.get(path, headers=good + [good[-1]]).status_code == 403
        assert api.get(path, headers=good).status_code == 200
