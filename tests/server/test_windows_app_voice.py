"""Real approval loop, simulated Windows package inventory and launch."""

from unittest.mock import Mock

import pytest

pytest.importorskip("fastapi")
from ultron.server import pc_control, ultron_brain, ultron_safety, windows_apps  # noqa: E402


@pytest.fixture
def desktop(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "apps.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (pc_control,))
    monkeypatch.setenv("ProgramData", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "user"))
    packages = [windows_apps.App("Claude", "Windows app", "Demo.Claude_1234!App")]
    monkeypatch.setattr(windows_apps, "_packages", lambda: packages)
    start = Mock()
    monkeypatch.setattr(windows_apps.os, "startfile", start, raising=False)

    def fail(*args):
        pytest.fail("Application requests must stay local")

    monkeypatch.setattr(ultron_brain, "_local", fail)
    monkeypatch.setattr(ultron_brain, "_chat_stream", fail)

    def say(text):
        return ultron_brain.reply("apps", [{"role": "user", "content": text}])

    return say, start, packages


def test_claude_desktop_requires_confirmation_and_revalidation(desktop):
    say, start, packages = desktop
    assert say("Hey Kim, open Claude Desktop.")[1]
    start.assert_not_called()
    assert "cancelled" in say("cancel")[0]
    start.assert_not_called()
    assert say("Launch Claude Desktop")[1]
    assert "Asked Windows" in say("confirm")[0]
    start.assert_called_once_with(r"shell:AppsFolder\Demo.Claude_1234!App")
    assert say("start Claude")[1]
    packages.clear()
    assert "changed" in say("yes")[0]
    assert start.call_count == 1


def test_shortcut_changed_during_approval(desktop, tmp_path):
    say, start, _ = desktop
    folder = tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    folder.mkdir(parents=True)
    shortcut = folder / "Spotify.lnk"
    shortcut.write_bytes(b"fake")
    assert say("Open Spotify")[1]
    shortcut.write_bytes(b"changed")
    assert "changed" in say("yes")[0]
    start.assert_not_called()
    assert say("open spotify")[1]
    say("yes")
    start.assert_called_once_with(str(shortcut))


def test_ambiguous_and_unrequested_launch_never_execute(desktop):
    say, start, packages = desktop
    packages.append(windows_apps.App("Claude", "Windows app", "Other_1234!App"))
    assert "Multiple" in say("open Claude")[0]
    assert not say("open Cla")[1]
    assert not say("open Unknown")[1]
    assert isinstance(
        pc_control.run("open_app", {"name": "calculator"}, "tell me a joke"), str
    )
    assert isinstance(
        pc_control.run("open_app", {"name": "calculator"}, "open notepad"), str
    )
    start.assert_not_called()


def test_alias_launch_waits_for_approval_and_reports_windows_failure(desktop):
    say, start, _ = desktop
    assert say("open calculator")[1]
    start.assert_not_called()
    start.side_effect = OSError("private diagnostic")
    assert say("yes") == ("Windows could not start that app.", False)
    start.assert_called_once_with("calc")


@pytest.mark.skipif(windows_apps.os.name != "nt", reason="Windows Shell required")
def test_windows_shell_inventory_is_readable():
    # Windows Server images may have no registered Store packages.
    apps = windows_apps.installed_packages()
    assert isinstance(apps, list)
    assert all(
        app.label and windows_apps._PACKAGE.fullmatch(app.target) for app in apps
    )
