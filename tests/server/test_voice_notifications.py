"""Synthetic Windows titles only. No access to the user's notification history."""

import time
from unittest.mock import Mock

import pytest

from ultron.server import voice_notifications as notices


@pytest.fixture(autouse=True)
def active_desktop(monkeypatch):
    monkeypatch.setattr(notices.app_tracker, "desktop_active", lambda: True)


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
    result = notices.summary("both", "test")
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
    result = notices.summary("both", "test")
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


def test_windows_listener_must_be_allowed_and_only_returns_titles(monkeypatch):
    import asyncio
    import sys
    from datetime import datetime
    from types import ModuleType, SimpleNamespace
    from unittest.mock import AsyncMock

    # Simulate the WinRT projection without querying the runner's notifications.
    name = "winrt.windows.ui.notifications"
    for module in (
        "winrt",
        "winrt.windows",
        "winrt.windows.ui",
        name,
        name + ".management",
    ):
        monkeypatch.setitem(sys.modules, module, ModuleType(module))
    monkeypatch.setattr(
        sys.modules[name], "NotificationKinds", SimpleNamespace(TOAST=8), raising=False
    )
    management = sys.modules[name + ".management"]
    listener = Mock()
    listener.get_notifications_async = AsyncMock()
    monkeypatch.setattr(
        management,
        "UserNotificationListener",
        SimpleNamespace(current=listener),
        raising=False,
    )
    monkeypatch.setattr(
        management,
        "UserNotificationListenerAccessStatus",
        SimpleNamespace(ALLOWED=1),
        raising=False,
    )

    listener.get_access_status.return_value = 0
    assert asyncio.run(notices._windows()) is None
    listener.get_notifications_async.assert_not_called()

    listener.get_access_status.return_value = 1
    item = Mock()
    item.creation_time = datetime.now()
    binding = Mock()
    binding.get_text_elements.return_value = [
        SimpleNamespace(text="Meeting"),
        SimpleNamespace(text="Private message body"),
    ]
    item.notification.visual.bindings = [binding]
    listener.get_notifications_async.return_value = [item]
    assert asyncio.run(notices._windows()) == [
        notices.Notice("Meeting", item.creation_time.timestamp())
    ]
    listener.get_notifications_async.assert_awaited_once_with(8)

    listener.get_access_status.side_effect = [1, 0]
    binding.get_text_elements.reset_mock()
    assert asyncio.run(notices._windows()) is None
    binding.get_text_elements.assert_not_called()


@pytest.fixture
def review(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    from ultron.server import assistant_tools, ultron_brain, ultron_safety, voice_modes

    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "review.sqlite")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(voice_modes, "_sessions", {})
    for method in ("_local", "_prefetch", "_chat_stream"):
        monkeypatch.setattr(ultron_brain, method, lambda *_: pytest.fail("provider"))
    windows = Mock(return_value=[notices.Notice("Budget meeting", time.time())])
    queued = Mock(return_value=[notices.Notice("Buy milk", time.time(), True)])
    monkeypatch.setattr(notices, "_read_windows", windows)
    monkeypatch.setattr(notices, "_pending", queued)

    def say(text):
        return ultron_brain.reply("review", [{"role": "user", "content": text}])

    return say, windows, queued


def test_queued_review_never_reads_windows(review):
    say, windows, queued = review
    prompt, pending = say("Hey Kim, read my queued reminders.")
    assert pending and "queued" in prompt and "Windows" not in prompt
    say("cancel")
    queued.assert_not_called()
    assert say("review my queued reminders")[1]
    result, pending = say("yes")
    assert not pending and "Buy milk" in result and "Windows" not in result
    windows.assert_not_called()
    queued.assert_called_once()


def test_windows_review_never_reads_reminders_even_when_unavailable(review):
    say, windows, queued = review
    prompt, pending = say("Summarize Windows notifications")
    assert pending and "Windows" in prompt and "reminder" not in prompt
    windows.assert_not_called()
    assert "Budget meeting" in say("confirm")[0]
    windows.return_value = None
    assert say("read my Windows notifications")[1]
    assert "unavailable" in say("yes")[0]
    queued.assert_not_called()


def test_revoked_notification_permission_prevents_both_reads(review):
    from ultron.server import voice_modes

    say, windows, queued = review
    assert say("What did I miss?")[1]
    voice_modes.command("review", "developer mode")
    assert say("yes")[0] == voice_modes.DENIED
    windows.assert_not_called()
    queued.assert_not_called()


@pytest.mark.parametrize(
    ("request_text", "checks", "reads"),
    [
        ("Read my queued reminders", [False], (0, 0)),
        ("Read Windows notifications", [True, False], (1, 0)),
        ("What did I miss?", [True, False], (1, 0)),
        ("What did I miss?", [True, True, False], (1, 1)),
    ],
)
def test_lock_during_review_discards_private_content(
    review, monkeypatch, request_text, checks, reads
):
    say, windows, queued = review
    assert say(request_text)[1]
    monkeypatch.setattr(notices.app_tracker, "desktop_active", Mock(side_effect=checks))
    answer, pending = say("confirm")
    assert not pending and answer.startswith("Review")
    assert "Budget" not in answer and "milk" not in answer
    assert (windows.call_count, queued.call_count) == reads


def test_combined_review_rechecks_reminder_access_before_read(review, monkeypatch):
    say, windows, queued = review
    assert say("What did I miss?")[1]
    monkeypatch.setattr(
        notices.voice_modes, "allows", lambda _, name: name != "list_reminders"
    )
    assert "unavailable" in say("yes")[0]
    windows.assert_not_called()
    queued.assert_not_called()


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"scope": "queued"},
        {"scope": "unknown", "session": "review"},
        {"scope": "windows", "session": "review", "queued": True},
        {"scope": "both", "session": 1},
        {"scope": "both", "session": "review"},
        {"scope": "unknown", "session": "review", "page": 2},
        {"scope": "windows", "session": "review", "page": 2, "queued": True},
        {"scope": "both", "session": 1, "page": 2},
    ],
)
def test_invalid_notice_scope_fails_closed(review, args):
    from ultron.server import assistant_tools

    _, windows, queued = review
    assert "new notification review" in assistant_tools.execute(
        "local_notifications", args
    )
    windows.assert_not_called()
    queued.assert_not_called()


def test_windows_pages_filter_before_slicing_and_require_fresh_consent(review):
    say, windows, queued = review
    now = time.time()
    windows.return_value = [
        notices.Notice("Urgent login code 123456", now),
        notices.Notice("Expired", now - 90000),
        notices.Notice("Urgent review", now - 60),
        *[notices.Notice(f"Update {i}", now - i) for i in range(11)],
    ]
    assert say("Read Windows notifications")[1]
    first = say("yes")[0]
    assert "read Windows notifications page 2" in first
    assert "Urgent review" in first and "Update 4" not in first
    prompt, pending = say("Read Windows notifications page two")
    assert pending and "page 2" in prompt and "Windows" in prompt
    say("cancel")
    windows.assert_called_once()
    assert say("Read Windows notifications page 2")[1]
    second, pending = say("confirm")
    assert not pending and "read Windows notifications page 3" in second
    assert second.count("Windows title:") == 5
    assert "Update 4" in second and "Update 8" in second
    assert "Update 3" not in second and "Update 9" not in second
    assert "123456" not in first + second and "Expired" not in first + second
    assert say("Read Windows notifications page three")[1]
    windows.return_value = []
    assert "No items on page 3" in say("yes")[0]
    assert windows.call_count == 3
    queued.assert_not_called()


def test_queued_pages_keep_their_source_and_recheck_lock(review, monkeypatch):
    say, windows, queued = review
    queued.return_value = [
        notices.Notice(f"Task {i}", time.time() - i, True) for i in range(6)
    ]
    assert say("Read queued reminders")[1]
    assert "read queued reminders page 2" in say("yes")[0]
    assert say("Read queued reminders page two")[1]
    assert "Task 5" in say("confirm")[0]
    assert say("Read queued reminders page two")[1]
    monkeypatch.setattr(notices.app_tracker, "desktop_active", lambda: False)
    assert "unavailable" in say("yes")[0]
    assert queued.call_count == 2
    windows.assert_not_called()


@pytest.mark.parametrize("page", ["zero", "-1", "two and delete", "1234567890123"])
def test_invalid_page_stays_local_without_reading(review, page):
    say, windows, queued = review
    answer, pending = say(f"Read notifications page {page}")
    assert not pending and "positive" in answer
    windows.assert_not_called()
    queued.assert_not_called()


@pytest.mark.parametrize("page", [True, 0, -1, "2", None, 10**12])
def test_bad_page_argument_prevents_both_reads(review, page):
    from ultron.server import assistant_tools

    _, windows, queued = review
    args = {"session": "review", "scope": "both", "page": page}
    assert "new notification review" in assistant_tools.execute(
        "local_notifications", args
    )
    windows.assert_not_called()
    queued.assert_not_called()


def test_combined_page_rebuilds_ranking_after_confirmation(review):
    say, windows, queued = review
    now = time.time()
    windows.return_value = [notices.Notice(f"News {i}", now - i) for i in range(5)]
    assert say("What did I miss?")[1]
    assert "read notifications page 2" in say("yes")[0]
    prompt, pending = say("Read notifications page two")
    assert pending and "Windows" in prompt and "queued" in prompt
    windows.assert_called_once()
    queued.assert_called_once()
    windows.return_value.append(notices.Notice("Critical alert", now))
    result = say("yes")[0]
    assert "News 3" in result and "News 4" in result and "News 2" not in result
    assert "Buy milk" not in result and "Critical alert" not in result
    assert windows.call_count == queued.call_count == 2
