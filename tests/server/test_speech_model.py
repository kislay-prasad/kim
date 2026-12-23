"""The installed app fetches its speech model once, then can hear at once."""

import time
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import speech_model  # noqa: E402


@pytest.fixture
def world(monkeypatch):
    state = SimpleNamespace(cached=False, fail=False, downloads=[])

    def fetch(name):
        state.downloads.append(name)
        if state.fail:
            raise OSError("C:/secret/path unreachable")
        state.cached = True

    config = SimpleNamespace(speech=SimpleNamespace(backend="auto", model="base"))
    monkeypatch.setattr(speech_model, "_config", lambda: config)
    monkeypatch.setattr(speech_model, "_cached", lambda name: state.cached)
    monkeypatch.setattr(speech_model, "_fetch", fetch)
    monkeypatch.setattr(speech_model, "_backend", lambda config: "whisper")
    monkeypatch.setattr(speech_model, "_JOB", {"thread": None, "error": ""})
    app = FastAPI()
    app.state.speech_backend = None
    app.include_router(speech_model.router)
    state.app, state.api = app, TestClient(app)
    return state


def status(world):
    for _ in range(200):
        body = world.api.get("/v1/speech/model").json()
        if not body["downloading"]:
            return body
        time.sleep(0.01)
    raise AssertionError("download never finished")


def test_nothing_downloads_until_asked(world):
    assert status(world) == {"ready": False, "downloading": False, "error": ""}
    assert world.downloads == []


def test_download_turns_speech_on_without_a_restart(world):
    world.api.post("/v1/speech/model", json={"confirm": True})
    assert status(world)["ready"] is True
    assert world.downloads == ["base"]
    assert world.app.state.speech_backend == "whisper"


def test_failure_is_reported_without_details_and_can_be_retried(world):
    world.fail = True
    world.api.post("/v1/speech/model", json={"confirm": True})
    body = status(world)
    assert body["ready"] is False and "internet" in body["error"]
    assert "secret" not in body["error"]
    world.fail = False
    world.api.post("/v1/speech/model", json={"confirm": True})
    assert status(world)["ready"] is True


def test_a_request_without_confirmation_is_refused(world):
    assert world.api.post("/v1/speech/model").status_code == 422
    assert (
        world.api.post("/v1/speech/model", json={"confirm": False}).status_code == 400
    )
    assert world.downloads == []


def test_only_the_standard_local_models_are_fetched(world, monkeypatch):
    config = SimpleNamespace(
        speech=SimpleNamespace(backend="auto", model="someone/other-model")
    )
    monkeypatch.setattr(speech_model, "_config", lambda: config)
    assert world.api.post("/v1/speech/model", json={"confirm": True}).status_code == 400
    assert world.downloads == []
