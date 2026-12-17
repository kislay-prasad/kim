"""Voice activity tests use a temporary SQLite store and no actual tracking."""

from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("fastapi")
from ultron.server import app_tracker as tracker  # noqa: E402
from ultron.server import assistant_tools, ultron_brain, ultron_safety  # noqa: E402


@pytest.fixture
def activity(tmp_path, monkeypatch):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(tracker, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(tracker, "_enabled", False)
    monkeypatch.setattr(tracker, "_revision", 0)
    monkeypatch.setattr(tracker, "_current", "")
    sample = Mock(return_value="VS Code")
    monkeypatch.setattr(tracker, "_foreground_app", sample)

    def fail(*args, **kwargs):
        pytest.fail("Activity recall must stay local")

    for name in ("_chat_stream", "_local", "_prefetch"):
        monkeypatch.setattr(ultron_brain, name, fail)

    def say(text, session="activity"):
        return ultron_brain.reply(
            session, [{"role": "user", "content": text}], local_only=False
        )

    return say, sample


def test_disabled_by_default_and_pause_aborts_in_progress_sample(activity):
    say, sample = activity
    today = date.today()
    tracker._sample(today)
    assert say("enable activity tracking")[1]
    say("cancel")
    tracker._sample(today)
    sample.assert_not_called()
    assert say("start app tracking")[1]
    say("yes")
    tracker._sample(today)
    assert tracker.usage()["current_app"] == "VS Code"

    def pause_mid_sample():
        assert say("pause activity tracking")[1]
        assert "paused" in say("yes")[0]
        return "Excel"

    sample.side_effect = pause_mid_sample
    tracker._sample(today)
    tracker._sample(today)
    assert sample.call_count == 2
    assert tracker.usage()["current_app"] is None
    assert "Excel" not in str(tracker.usage())
    assert "off" in say("is activity tracking on?")[0]


def test_stale_opt_in_cannot_restart_tracking(activity):
    say, _ = activity
    assert say("enable activity tracking")[1]
    assert say("enable activity tracking", "other")[1]
    say("yes", "other")
    assert say("stop activity tracking", "other")[1]
    say("yes", "other")
    assert "changed" in say("yes")[0]
    assert not tracker.usage()["enabled"]


def test_local_ranked_summary_retention_and_no_model_tool(activity):
    say, _ = activity
    today = date.today()
    yesterday = (today - timedelta(days=1)).isoformat()
    expired = (today - timedelta(days=7)).isoformat()
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO activity_totals VALUES(?,?,?)",
            [
                (yesterday, "Word", 60),
                (yesterday, "VS Code", 360),
                (expired, "Excel", 900),
            ],
        )
    assert say("Hey Kim, what was I working on yesterday?")[1]
    say("cancel")
    assert say("what apps did I use yesterday")[1]
    summary = say("yes")[0]
    assert "7.0 minutes" in summary and summary.index("VS Code") < summary.index("Word")
    assert "VS Code" not in str(ultron_safety.recent_actions())
    assert all(t["function"]["name"] != "app_usage" for t in ultron_brain._tools())
    with ultron_safety.db() as con:
        assert con.execute("SELECT count(*) FROM activity_totals").fetchone() == (2,)


def test_only_known_non_browser_apps():
    for app in ("firefox.exe", "msedge.exe", "Chrome.EXE", "brave.exe", "unknown.exe"):
        assert tracker._allowed(app) is None
    assert tracker._allowed("Code.exe") == "VS Code"
