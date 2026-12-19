"""Synthetic Windows titles only. No access to the user's notification history."""

import time
from unittest.mock import Mock

import pytest

from ultron.server import voice_notifications as notices


@pytest.mark.parametrize(
    "title",
    [
        "Your security code is 123 456",
        "Your login code is 12-34-56",
        "Your one-time code is AB-CD-EF",
        "2FA code 321 567",
        "MFA request: pick 23",
        "Use 731 942 to continue",
        "Use 45-32-89 to continue",
        "Use 7 1 2 5 to continue",
        "Use 1 23 456 to continue",
        "Your access code is BLUE-FISH",
        "ＯＴＰ：ＡＢＣ",
        "Your one‑time password is ready",
    ],
)
def test_sensitive_title_is_never_spoken(monkeypatch, title):
    now = time.time()
    monkeypatch.setattr(notices, "_read_windows", lambda: [notices.Notice(title, now)])
    monkeypatch.setattr(notices, "_pending", lambda: [notices.Notice(title, now, True)])
    result = notices.summary()
    assert "0 available, 2 hidden." in result
    assert title not in result


def test_negated_priority_does_not_outrank_real_alerts(monkeypatch):
    now = time.time()
    titles = [
        "Not urgent: weekly summary",
        "Non-urgent recap",
        "Meeting at noon",
        "Critical update",
        "Not urgent yesterday, emergency today",
    ]
    items = [notices.Notice(title, now - i) for i, title in enumerate(titles)]
    monkeypatch.setattr(notices, "_read_windows", lambda: items)
    monkeypatch.setattr(notices, "_pending", list)
    result = notices.summary()
    order = sorted(titles, key=result.index)
    assert order == [titles[i] for i in (3, 4, 2, 0, 1)]


def test_notification_consent_and_audit(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    from ultron.server import assistant_tools, ultron_brain, ultron_safety

    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "test.sqlite")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    blocked = Mock(side_effect=AssertionError("Unexpected provider call"))
    for method in ("_local", "_prefetch", "_chat_stream"):
        monkeypatch.setattr(ultron_brain, method, blocked)
    read = Mock(return_value=[notices.Notice("Login code AB-CD", time.time())])
    monkeypatch.setattr(notices, "_read_windows", read)

    def say(text):
        return ultron_brain.reply("notice", [{"role": "user", "content": text}])

    assert say("Hey Kim, what did I miss?")[1]
    say("cancel")
    assert say("Read my notifications")[1]
    read.assert_not_called()
    assert "0 available, 1 hidden" in say("yes")[0]
    read.assert_called_once()
    blocked.assert_not_called()
    assert "AB-CD" not in str(ultron_safety.recent_actions())
