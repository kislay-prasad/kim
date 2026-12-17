"""Local project edits require approval of the reviewed version."""

import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import assistant_tools, ultron_brain, ultron_safety, voice_projects  # noqa: E402


@pytest.fixture
def say(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))

    def fail(*a, **kw):
        pytest.fail("Unexpected provider access")

    for method in ("_prefetch", "_chat_stream", "_local"):
        monkeypatch.setattr(ultron_brain, method, fail)

    def send(text, session="projects"):
        return ultron_brain.reply(
            session, [{"role": "user", "content": text}], local_only=False
        )

    return send


def test_project_lifecycle_and_local_view(say):
    assert say("Hey Kim, create project Atlas.")[1]
    assert not voice_projects.snapshots()
    say("cancel")
    assert not voice_projects.snapshots()
    say("create project Atlas")
    assert "project 1" in say("yes")[0]
    fields = {
        "objective": "launch",
        "decision": "use blue",
        "task": "finish design",
        "deadline": "2027-07-19",
        "milestone": "first build",
        "blocker": "missing data",
    }
    for field, value in fields.items():
        assert say(f"set project 1 {field} to {value}")[1]
        assert "updated" in say("yes")[0]
    assert "Atlas" in say("list my projects")[0]
    assert "missing data" in say("show project 1")[0]
    assert "finish design" in say("morning brief")[0]
    assert "Atlas" not in str(ultron_safety.recent_actions())
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    with TestClient(app, base_url="http://localhost") as client:
        url = "/v1/ultron/projects"
        assert (
            client.get(url, headers={"Origin": "https://example.invalid"}).status_code
            == 403
        )
        response = client.get(url)
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["projects"] == [
            {"id": 1, "name": "Atlas", "details": fields}
        ]
    assert say("delete project 1")[1]
    assert "deleted" in say("yes")[0]
    assert not voice_projects.snapshots()


def test_stale_deletion_and_invalid_deadline(say):
    say("create project Apollo")
    say("yes")
    assert not say("set project 1 deadline to 2027-02-30")[1]
    say("delete project 1")
    say("set project 1 task to test the build", "other")
    say("yes", "other")
    assert "changed" in say("yes")[0]
    assert "test the build" in say("show project 1")[0]
