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


@pytest.fixture
def layout(desktop, monkeypatch):
    from ultron.server import window_layout as layout

    say, _, _ = desktop
    monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (layout,))
    items = [layout.Window(101, 10, 1.5, "code"), layout.Window(102, 20, 2.5, "msedge")]
    monkeypatch.setattr(layout, "inventory", lambda: items)
    bounds = ((0, 0, 960, 1040), (960, 0, 960, 1040))
    monkeypatch.setattr(layout, "halves", lambda: bounds)
    change = Mock(return_value=True)
    monkeypatch.setattr(layout, "_change", change)
    return say, items, change, bounds


def test_focus_and_arrange_only_after_exact_confirmation(layout):
    from unittest.mock import call

    say, items, change, bounds = layout
    command = "Put VS Code on the left and Edge on the right"
    assert say(command)[1]
    say("cancel")
    change.assert_not_called()
    assert say(command)[1]
    assert "arranged" in say("yes")[0]
    assert change.call_args_list == [
        call(items[0], bounds[0]),
        call(items[1], bounds[1]),
    ]
    assert say("focus Edge")[1]
    assert "focused" in say("yes")[0]
    change.assert_called_with(items[1], None)
    assert "msedge" not in str(ultron_safety.recent_actions())


def test_layout_rechecks_process_and_duplicate_windows(layout, monkeypatch):
    from dataclasses import replace

    say, items, change, _ = layout
    assert say("focus VS Code")[1]
    items[0] = replace(items[0], created=10.7)
    assert "changed" in say("yes")[0]
    items.append(replace(items[0], hwnd=103))
    assert not say("focus VS Code")[1]
    monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: False)
    assert "disabled" in say("focus Edge")[0]
    change.assert_not_called()


def test_layout_reports_partial_failure(layout):
    say, _, change, _ = layout
    change.side_effect = [True, False]
    assert say("Put VS Code on the left and Edge on the right")[1]
    assert "Verified 1 of 2" in say("yes")[0]
