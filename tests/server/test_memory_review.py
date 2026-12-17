"""Run voice and review requests through a real local database."""

import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import assistant_tools, ultron_brain, ultron_safety  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "test.sqlite")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(
        ultron_brain, "_local", lambda *_: pytest.fail("unexpected model")
    )
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        yield c


def say(client, text, conv="a"):
    res = client.post(
        "/v1/ultron/reply",
        json={"conversation_id": conv, "messages": [{"role": "user", "content": text}]},
    )
    assert res.status_code == 200
    return res.json()["text"]


def test_preview_edit_remove_and_review(client):
    assert "Say yes" in say(client, "remember that I like green tea")
    say(client, "yes")
    path = "/v1/ultron/memories"
    assert (
        client.get(path, headers={"Origin": "https://example.invalid"}).status_code
        == 403
    )
    response = client.get(path)
    assert response.headers["cache-control"] == "no-store"
    (row,) = response.json()["memories"]
    assert row["fact"] == "I like green tea" and row["timestamp"] > 0
    assert "green tea" in say(client, "edit memory 1 to I like coffee")
    say(client, "cancel")
    assert assistant_tools.memory_facts() == ["I like green tea"]
    assert "coffee" in say(client, "edit memory 1 to I like coffee")
    assert "updated" in say(client, "yes")
    assert "coffee" in say(client, "delete memory 1")
    assert assistant_tools.memory_facts() == ["I like coffee"]
    assert "deleted" in say(client, "yes")
    assert not client.get(path).json()["memories"]
    logs = str(ultron_safety.recent_actions())
    assert "coffee" not in logs and "green tea" not in logs


def test_old_approval_cannot_delete_changed_fact(client):
    say(client, "remember that I like green tea")
    say(client, "yes")
    say(client, "delete memory 1")
    say(client, "edit memory 1 to My favourite colour is blue", "b")
    say(client, "yes", "b")
    assert "No change" in say(client, "yes")
    assert "number" in assistant_tools.run("forget", {"fact": "%"}, "forget everything")
    assert assistant_tools.memory_facts() == ["My favourite colour is blue"]


def test_new_memory_does_not_erase_an_old_one(client):
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO memory (fact,ts) VALUES (?,1)", [(str(i),) for i in range(200)]
        )
    say(client, "remember that I like green tea")
    say(client, "yes")
    assert len(client.get("/v1/ultron/memories").json()["memories"]) == 201
