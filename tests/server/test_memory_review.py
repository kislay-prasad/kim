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


def test_numbered_memory_read_and_source_are_private(client, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Private memory request reached a provider")

    monkeypatch.setattr(ultron_brain, "_chat_stream", forbidden)
    monkeypatch.setattr(ultron_brain, "_prefetch", forbidden)
    for i in range(7):
        say(client, f"remember that Item {i} is violet")
        say(client, "yes")
    prompt = say(client, "Hey Kim, read memory one.")
    assert "Say yes" in prompt and "violet" not in prompt
    say(client, "cancel")
    assert "Say yes" in say(client, "Read memory number 1")
    assert "Item 0 is violet" in say(client, "yes")
    assert "Say yes" in say(client, "Where did memory one come from?")
    source = say(client, "yes")
    assert "approved save" in source and "violet" not in source
    assert "violet" not in str(ultron_safety.recent_actions())
    assert "number" in say(client, "read memory zero")
    assert "number" in say(client, "read memory one and two")


def test_source_survives_edits_without_retaining_old_text(client):
    path = "/v1/ultron/memories"
    say(client, "remember that I enjoy hiking")
    say(client, "cancel")
    with ultron_safety.db() as con:
        assert not con.execute("SELECT * FROM memory_source").fetchall()
    say(client, "remember that I enjoy hiking")
    say(client, "yes")
    (original,) = client.get(path).json()["memories"]
    assert original["created_at"] == original["timestamp"]
    assert original["source"] == "approved_save"
    assert "Say yes" in say(client, "Edit memory one to I enjoy walking")
    say(client, "yes")
    (edited,) = client.get(path).json()["memories"]
    assert edited["created_at"] == original["created_at"]
    assert edited["source"] == "approved_edit"
    say(client, "remember that I enjoy walking")
    say(client, "yes")
    assert client.get(path).json()["memories"] == [edited]
    say(client, "where did memory 1 come from")
    text = say(client, "yes")
    assert "approved edit" in text and "hiking" not in text and "walking" not in text
    assert "Say yes" in say(client, "Delete memory one")
    say(client, "yes")
    with ultron_safety.db() as con:
        assert not con.execute("SELECT * FROM memory_source").fetchall()


def test_legacy_memory_never_invents_provenance(client):
    with ultron_safety.db() as con:
        con.execute("INSERT INTO memory VALUES(7,'An older entry',123)")
    path = "/v1/ultron/memories"
    (row,) = client.get(path).json()["memories"]
    assert row["source"] == "unknown" and row["created_at"] is None
    say(client, "Where did memory seven come from?")
    assert "unknown" in say(client, "yes")
    say(client, "Edit memory seven to New approved entry")
    assert "updated" in say(client, "yes")
    (row,) = client.get(path).json()["memories"]
    assert row["source"] == "approved_edit" and row["created_at"] is None
    say(client, "Where did memory 7 come from?")
    assert "unknown" in say(client, "yes")


def test_memory_read_rechecks_record_and_mode(client, monkeypatch):
    from ultron.server import voice_modes

    monkeypatch.setattr(voice_modes, "_sessions", {})
    say(client, "remember that My hobby is sailing")
    say(client, "yes")
    assert "Say yes" in say(client, "read memory one")
    say(client, "edit memory 1 to My hobby is skiing", "b")
    say(client, "yes", "b")
    assert "changed" in say(client, "yes")
    assert "Say yes" in say(client, "read memory one")
    voice_modes.command("a", "companion mode")
    assert say(client, "yes") == voice_modes.DENIED
    assert say(client, "read memory one") == voice_modes.DENIED
    assert "skiing" not in str(ultron_safety.recent_actions())


def test_stale_approval_and_source_rejected_even_when_timestamp_reused(client):
    say(client, "remember that I enjoy cycling")
    say(client, "yes")
    assert "Say yes" in say(client, "read memory one")
    with ultron_safety.db() as con:
        con.execute("UPDATE memory SET fact='Different private entry' WHERE id=1")
    assert "changed" in say(client, "yes")
    (row,) = client.get("/v1/ultron/memories").json()["memories"]
    assert row["source"] == "unknown" and row["created_at"] is None


def test_failed_edit_does_not_change_attribution(client):
    for fact in ("River", "Forest"):
        say(client, f"remember that {fact}")
        say(client, "yes")
    path = "/v1/ultron/memories"
    before = client.get(path).json()
    say(client, "edit memory number one to Forest")
    assert "No change" in say(client, "yes")
    assert client.get(path).json() == before


@pytest.mark.parametrize(
    "request_text",
    [
        "remember that I like coffee",
        "edit memory one to I like coffee",
        "delete memory 1",
    ],
)
def test_pending_memory_writes_recheck_mode(client, monkeypatch, request_text):
    from ultron.server import voice_modes

    monkeypatch.setattr(voice_modes, "_sessions", {})
    say(client, "remember that I like tea")
    say(client, "yes")
    assert "Say yes" in say(client, request_text)
    voice_modes.command("a", "companion mode")
    assert say(client, "yes") == voice_modes.DENIED
    assert assistant_tools.memory_facts() == ["I like tea"]


def test_spoken_memory_numbers_keep_approvals_and_identity(client, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Memory command reached a provider")

    monkeypatch.setattr(ultron_brain, "_chat_stream", forbidden)
    monkeypatch.setattr(ultron_brain, "_prefetch", forbidden)
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO memory VALUES(?,?,1)",
            [(20, "Neighbour"), (21, "Violet"), (100, "Amber")],
        )
    prompt = say(client, "Hey Kim, read memory number twenty-one.")
    assert "memory 21" in prompt and "Violet" not in prompt
    assert "Violet" in say(client, "yes")
    assert "Say yes" in say(client, "Edit memory TWENTY ONE to Indigo")
    say(client, "cancel")
    assert "Violet" in assistant_tools.memory_facts()
    assert "Say yes" in say(client, "Edit memory twenty-one to Indigo")
    assert "updated" in say(client, "yes")
    assert "Say yes" in say(client, "Where did memory twenty one come from?")
    assert "approved edit" in say(client, "yes")
    assert "Say yes" in say(client, "Delete memory one hundred")
    assert "Amber" in assistant_tools.memory_facts()
    assert "deleted" in say(client, "yes")
    assert assistant_tools.memory_facts() == ["Indigo", "Neighbour"]
    for word in ("Indigo", "Violet", "Amber"):
        assert word not in str(ultron_safety.recent_actions())


def test_ambiguous_memory_numbers_never_select_a_prefix(client):
    with ultron_safety.db() as con:
        con.execute("INSERT INTO memory VALUES(20,'Private',1)")
        con.execute("INSERT INTO memory VALUES(123456789012345,'Large',1)")
    for token in ("twenty zero", "twenty 1", "twenty-one and two", "one hundred one"):
        for action in ("read", "delete", "edit"):
            suffix = " to Replacement" if action == "edit" else ""
            reply = say(client, f"{action} memory {token}{suffix}")
            assert "number" in reply and "Private" not in reply
            assert "a" not in ultron_brain._DRAFTS
    assert "Say yes" in say(client, "read memory 123456789012345")
    assert "Large" in say(client, "yes")
