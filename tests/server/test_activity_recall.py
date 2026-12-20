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
    monkeypatch.setattr(tracker, "_breaks", False)
    monkeypatch.setattr(tracker, "_focus_seconds", 0)
    monkeypatch.setattr(tracker, "_last_sample", 0)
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


def test_break_suggestions_have_separate_consent_and_stop_on_pause(activity):
    say, _ = activity
    enable = "enable break suggestions"
    assert not say(enable)[1]
    assert say("enable activity tracking")[1]
    say("yes")
    assert say(enable)[1]
    say("cancel")
    assert not tracker._breaks
    assert say(enable)[1]
    assert say(enable, "other")[1]
    assert "suggestions on" in say("yes")[0]
    assert say("disable break suggestions")[1]
    assert "suggestions off" in say("yes")[0]
    assert "changed" in say("yes", "other")[0]
    assert not tracker._breaks
    assert say(enable)[1]
    say("yes")
    assert say("pause activity tracking")[1]
    say("yes")
    assert not tracker._breaks


def test_visual_break_budget_and_quiet_hours(activity, monkeypatch):
    from datetime import datetime

    say, _ = activity
    for cmd in ["enable activity tracking", "enable break suggestions"]:
        assert say(cmd)[1]
        say("yes")
    clock = Mock()
    monkeypatch.setattr(tracker, "datetime", clock)
    monkeypatch.setattr(ultron_brain, "_check", lambda request: None)
    monkeypatch.setattr(assistant_tools, "pop_events", lambda: [])
    monkeypatch.setattr("ultron.server.sentinel_mode.look", lambda: "orb")

    def poll(hour, day=12):
        clock.now.return_value = datetime(2026, 6, day, hour)
        tracker._focus_seconds = 3600
        tracker._last_sample = tracker.time.monotonic()
        assert not ultron_brain.ultron_events(None, "desktop", True, True)["suggestion"]
        assert not ultron_brain.ultron_events(None, "hud", True, False)["suggestion"]
        reply = ultron_brain.ultron_events(None, "hud", True, True)
        assert not reply["events"]
        return reply["suggestion"]

    assert not poll(8)
    assert "break" in poll(9)
    assert not poll(11)
    assert "break" in poll(12)
    assert say("disable break suggestions")[1]
    say("yes")
    assert say("enable break suggestions")[1]
    say("yes")
    assert not poll(16)
    assert not poll(18, 13)
    assert poll(10, 14)


def test_break_observation_resets_on_gaps_or_different_apps(activity):
    say, _ = activity
    for cmd in ["enable activity tracking", "enable break suggestions"]:
        assert say(cmd)[1]
        say("yes")
    tracker._current = "VS Code"
    for tick in range(5, 3601, 5):
        tracker._observe("VS Code", tick)
    assert tracker._focus_seconds == 3600
    tracker._observe("VS Code", 3620)
    assert tracker._focus_seconds == 5
    tracker._observe("VS Code", 3625)
    tracker._observe("Word", 3630)
    assert tracker._focus_seconds == 5
    tracker._observe("", 3635)
    assert tracker._focus_seconds == 0


@pytest.fixture
def desktop(monkeypatch):
    import ctypes

    import psutil

    user, kernel = Mock(), Mock()
    libs = {"user32": user, "kernel32": kernel}
    monkeypatch.setattr(ctypes, "WinDLL", libs.get, raising=False)
    process = Mock()
    process.return_value.name.return_value = "WINWORD.EXE"
    monkeypatch.setattr(psutil, "Process", process)
    kernel.GetCurrentThreadId.return_value = 123
    kernel.GetTickCount.return_value = 100
    user.GetThreadDesktop.return_value = 2**34 + 4
    user.GetForegroundWindow.return_value = 2**34 + 5

    def active(handle, index, result, size, needed):
        assert handle == 2**34 + 4 and index == 6
        result._obj.value = 1
        return 1

    def identify(handle, pid):
        assert handle == 2**34 + 5
        pid._obj.value = 777
        return 999

    user.GetUserObjectInformationW.side_effect = active
    user.GetWindowThreadProcessId.side_effect = identify
    return user, kernel, process


def test_active_desktop_requires_stable_foreground(desktop):
    user, _, process = desktop
    assert tracker._foreground_app() == "Word"
    process.assert_called_once_with(777)
    assert user.GetUserObjectInformationW.call_count == 2
    user.GetForegroundWindow.side_effect = [2**34 + 5, 88]
    assert tracker._foreground_app() is None


@pytest.mark.parametrize("reason", ["no desktop", "locked", "denied", "idle", "pid"])
def test_activity_skips_unavailable_input_before_reading_process(desktop, reason):
    user, kernel, process = desktop
    if reason == "no desktop":
        user.GetThreadDesktop.return_value = None
    elif reason in {"locked", "denied"}:
        user.GetUserObjectInformationW.side_effect = None
        user.GetUserObjectInformationW.return_value = int(reason == "locked")
    elif reason == "idle":
        kernel.GetTickCount.return_value = tracker.IDLE_LIMIT_S * 1000
    else:
        user.GetWindowThreadProcessId.side_effect = None
        user.GetWindowThreadProcessId.return_value = 0
    assert tracker._foreground_app() is None
    process.assert_not_called()


def test_lock_during_process_lookup_discards_sample(desktop):
    user, _, process = desktop

    def lock():
        user.GetUserObjectInformationW.side_effect = None
        user.GetUserObjectInformationW.return_value = 1
        return "WINWORD.EXE"

    process.return_value.name.side_effect = lock
    assert tracker._foreground_app() is None


def test_native_activity_error_clears_focus_without_recording(activity):
    say, sample = activity
    assert say("start app tracking")[1]
    say("yes")
    tracker._sample(date.today())
    sample.side_effect = OSError("input desktop inaccessible")
    tracker._sample(date.today())
    data = tracker.usage()
    assert data["current_app"] is None
    assert data["total_minutes"] == round(tracker.INTERVAL_S / 60, 1)


def test_idle_check_accepts_recent_input_across_tick_wrap(desktop):
    user, kernel, _ = desktop

    def last_input(info):
        info._obj.dwTime = 0xFFFFFFF0
        return 1

    user.GetLastInputInfo.side_effect = last_input
    kernel.GetTickCount.return_value = 15
    assert tracker._foreground_app() == "Word"
    kernel.GetTickCount.return_value = tracker.IDLE_LIMIT_S * 1000 - 16
    assert tracker._foreground_app() is None


@pytest.fixture
def history(activity):
    say, _ = activity
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO activity_totals VALUES (?,?,?)",
            [(date.today().isoformat(), name, 120) for name in ("Word", "Excel")],
        )
        con.execute("INSERT INTO goals(title) VALUES ('keep me')")
    return say


def test_clear_only_reviewed_app_totals(history):
    prompt, pending = history("Hey Kim, clear my activity history.")
    assert pending and "2" in prompt and "confirm" in prompt
    assert "Excel" not in prompt and "Word" not in prompt
    assert len(tracker.usage()["apps"]) == 2
    assert "cleared" in history("Confirm.")[0].lower()
    assert not tracker.usage()["apps"]
    assert "Excel" not in str(ultron_safety.recent_actions())
    assert not history("clear activity history")[1]
    with ultron_safety.db() as con:
        assert con.execute("SELECT title FROM goals").fetchall() == [("keep me",)]


@pytest.mark.parametrize("reply", ["cancel", "yes", "send it", "okay", "go ahead"])
def test_history_clear_requires_explicit_confirmation(history, reply):
    assert history("delete my app activity history")[1]
    assert not history(reply)[1]
    assert len(tracker.usage()["apps"]) == 2


def test_history_clear_rejects_changed_rows_even_with_same_count(history):
    assert history("clear activity history")[1]
    with ultron_safety.db() as con:
        con.execute("UPDATE activity_totals SET seconds=180 WHERE app='Excel'")
    assert "changed" in history("confirm")[0]
    assert tracker.usage()["total_minutes"] == 5


def test_history_clear_requires_pause_and_rejects_old_approval(history):
    assert history("clear activity history")[1]
    assert history("start activity tracking", "other")[1]
    history("yes", "other")
    assert "changed" in history("confirm")[0]
    prompt, pending = history("clear activity history")
    assert not pending and "pause" in prompt.lower()
    assert tracker.usage()["enabled"] and len(tracker.usage()["apps"]) == 2


@pytest.mark.parametrize(
    "command", ["clear activity history", "show my activity today"]
)
def test_activity_permission_rechecked_before_execution(history, monkeypatch, command):
    from ultron.server import voice_modes

    assert history(command)[1]
    monkeypatch.setattr(voice_modes, "allows", lambda *_: False)
    assert history("confirm") == (voice_modes.DENIED, False)
    assert len(tracker.usage()["apps"]) == 2


def test_ambiguous_history_request_never_widens_scope(history):
    reply, pending = history("clear my activity history for yesterday")
    assert not pending and "all" in reply
    assert len(tracker.usage()["apps"]) == 2


def test_notice_presence_does_not_inspect_apps(desktop):
    user, kernel, process = desktop
    assert tracker.desktop_active()
    kernel.GetTickCount.return_value = tracker.IDLE_LIMIT_S * 1000
    assert not tracker.desktop_active()
    kernel.GetTickCount.return_value = 100
    user.GetUserObjectInformationW.side_effect = None
    user.GetUserObjectInformationW.return_value = 1
    assert not tracker.desktop_active()
    user.GetUserObjectInformationW.side_effect = OSError("access denied")
    assert not tracker.desktop_active()
    user.GetLastInputInfo.return_value = 0
    assert not tracker.desktop_active()
    user.GetForegroundWindow.assert_not_called()
    process.assert_not_called()
