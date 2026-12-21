"""Unsupported surfaces must never treat explicit dictation as a model instruction."""

import pytest

pytest.importorskip("fastapi")
from ultron.server import assistant_tools, ultron_brain, ultron_safety  # noqa: E402


@pytest.mark.parametrize("local_only", [True, False])
@pytest.mark.parametrize(
    "phrase",
    [
        "Dictate: yes",
        "Hey Kim, dictate send it.",
        "Start dictation.",
        "Please dictate remember that my favourite colour is blue",
    ],
)
def test_dictation_does_not_approve_or_infer(monkeypatch, tmp_path, phrase, local_only):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))

    def forbidden(*a, **kw):
        pytest.fail("Dictation reached an inference or external service")

    for method in ("_chat_stream", "_prefetch", "_local"):
        monkeypatch.setattr(ultron_brain, method, forbidden)

    def ask(text):
        return ultron_brain.reply(
            "dictation-test", [{"role": "user", "content": text}], local_only=local_only
        )

    assert ask("Remember that I like tea")[1]
    result, pending = ask(phrase)
    assert "Dictate" in result and not pending
    assert not assistant_tools.memory_facts()
    assert "colour" not in str(ultron_safety.recent_actions())
