"""Voice transcripts exercise the real tools and an isolated SQLite database."""

import pytest

pytest.importorskip("fastapi")
from ultron.server import assistant_tools, pc_control, ultron_brain, ultron_safety  # noqa: E402


@pytest.fixture
def say(tmp_path, monkeypatch):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "voice.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools, pc_control))

    def offline(*args, **kwargs):
        pytest.fail("Offline commands must not call a model or prefetch")

    for method in ("_prefetch", "_chat", "_chat_stream", "_local"):
        monkeypatch.setattr(ultron_brain, method, offline)

    def send(text):
        return ultron_brain.reply("voice-test", [{"role": "user", "content": text}])

    return send


def test_memory_approval_and_privacy(say):
    assert say("Hey Kim, remember that I prefer jasmine tea")[1]
    assert assistant_tools.memory_facts() == []
    assert not say("cancel")[1]
    assert assistant_tools.memory_facts() == []
    assert say("Remember that I prefer jasmine tea")[1]
    assert "Remembered" in say("yes")[0]
    assert "jasmine tea" in say("what do you remember about me?")[0]
    assert "jasmine tea" not in str(ultron_safety.recent_actions())


def test_reminder_keeps_approved_due_time(say):
    prompt, pending = say("Kim, remind me in ten minutes to stretch")
    assert pending and "stretch" in prompt
    due = ultron_brain._DRAFTS["voice-test"]["args"]["due"]
    with ultron_safety.db() as con:
        assert con.execute("SELECT COUNT(*) FROM reminders").fetchone()[0] == 0
    assert "Reminder set" in say("confirm")[0]
    assert "stretch" in say("list my reminders")[0]
    with ultron_safety.db() as con:
        assert con.execute("SELECT due,text FROM reminders").fetchall() == [
            (due, "stretch")
        ]
    assert "stretch" not in str(ultron_safety.recent_actions())


def test_invalid_or_declined_reminder(say):
    assert not say("remind me in 0 minutes to leave")[1]
    assert say("Remind me in 2 hours to call Kim")[1]
    assert not say("no")[1]
    assert "no upcoming reminders" in say("show reminders")[0]


def test_health_report_and_help(say, monkeypatch):
    monkeypatch.setattr(
        pc_control,
        "run",
        lambda *_: {"cpu_pct": 20, "ram_used_pct": 65, "disk_c_free_gb": 45},
    )
    assert "20 percent" in say("Hey Kim, check my laptop health")[0]
    assert "List my reminders" in say("What can you do offline?")[0]


def test_local_only_uses_command_then_loopback_ollama(say, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    calls = []

    def local(messages):
        calls.append(messages[-1]["content"])
        return {"content": "Local reply"}

    monkeypatch.setattr(ultron_brain, "_local", local)
    monkeypatch.setattr(ultron_brain, "LOCAL_URL", "http://localhost:11434")
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    with TestClient(app, base_url="http://127.0.0.1") as client:

        def send(text):
            response = client.post(
                "/v1/ultron/reply/stream",
                json={
                    "local_only": True,
                    "conversation_id": "local-voice",
                    "messages": [{"role": "user", "content": text}],
                },
            )
            assert response.status_code == 200
            return response.text

        assert "Say yes" in send("Remember that I like tea")
        assert "Remembered" in send("yes")
        assert not calls
        assert send("tell me a story") == "Local reply"
        monkeypatch.setattr(ultron_brain, "LOCAL_URL", "https://example.invalid")
        assert "on this computer" in send("tell me another story")
        assert calls == ["tell me a story"]
