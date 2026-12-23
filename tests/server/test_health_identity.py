"""The KIM desktop app connects only to a server that says it is KIM."""

from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server.routes import router  # noqa: E402


def test_health_says_it_is_kim():
    app = FastAPI()
    app.include_router(router)
    app.state.engine = SimpleNamespace(health=lambda: True)

    assert TestClient(app).get("/health").json() == {"status": "ok", "app": "kim"}
