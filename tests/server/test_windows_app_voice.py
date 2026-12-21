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


@pytest.fixture
def closing(desktop, monkeypatch):
    from ultron.server import window_close, window_layout

    say, _, _ = desktop
    monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(window_close.app_tracker, "desktop_active", lambda: True)
    target = window_layout.Window(501, 12, 19.0, "notepad")
    inventory = [target]
    user = Mock()
    user.GetForegroundWindow.return_value = target.hwnd
    user.GetLastActivePopup.return_value = target.hwnd
    user.IsWindowEnabled.return_value = True
    user.PostMessageW.return_value = True
    user.IsWindow.return_value = False
    monkeypatch.setattr(window_layout, "_user", lambda: user)
    monkeypatch.setattr(window_layout, "inventory", lambda: inventory)
    monkeypatch.setattr(window_layout, "_identity", lambda *_: target)
    process = Mock()
    process.username.return_value = "local-owner"
    monkeypatch.setattr(window_close.psutil, "Process", Mock(return_value=process))
    yield say, user, inventory, process
    process.terminate.assert_not_called()
    process.kill.assert_not_called()
    user.SendMessageW.assert_not_called()


def test_close_direct_only_and_verified_window_disappearance(closing):
    say, user, _, _ = closing
    assert all(t["function"]["name"] != "close_app" for t in ultron_brain._tools())
    prompt, pending = say("Could you close Notepad please?")
    assert pending and "save prompt" in prompt
    user.PostMessageW.assert_not_called()
    assert "window closed" in say("confirm")[0]
    user.PostMessageW.assert_called_once()
    handle, *rest = user.PostMessageW.call_args.args
    assert handle.value == 501 and rest == [0x10, 0, 0]
    assert "notepad" not in str(ultron_safety.recent_actions()).lower()


@pytest.mark.parametrize(
    "fault",
    [
        "cancel",
        "yes",
        "focus",
        "changed",
        "duplicate",
        "dialog",
        "owner",
        "lock",
        "disabled",
        "mode",
        "expired",
    ],
)
def test_refuse_unverified_or_unapproved_close(closing, monkeypatch, fault):
    from dataclasses import replace

    from ultron.server import app_tracker, voice_modes

    say, user, inventory, process = closing
    monkeypatch.setattr(voice_modes, "_sessions", {})
    assert say("Close Notepad")[1]
    if fault == "focus":
        user.GetForegroundWindow.return_value = 999
    if fault == "changed":
        inventory[0] = replace(inventory[0], created=20.0)
    if fault == "duplicate":
        inventory.append(replace(inventory[0], hwnd=502))
    if fault == "dialog":
        user.GetLastActivePopup.return_value = 502
    if fault == "owner":
        process.username.side_effect = ["other", "local-owner"]
    if fault == "lock":
        monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
    if fault == "disabled":
        monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: False)
    if fault == "mode":
        voice_modes.command("apps", "companion mode")
    if fault == "expired":
        ultron_brain._DRAFTS["apps"]["expires"] = 0
    say(fault if fault in {"cancel", "yes"} else "confirm")
    user.PostMessageW.assert_not_called()
    assert "apps" not in ultron_brain._DRAFTS


@pytest.mark.parametrize("fault", ["dialog", "denied", "error"])
def test_close_never_retries_or_answers_a_dialog(closing, fault):
    say, user, _, _ = closing
    assert say("Quit Notepad")[1]

    def request(*_):
        if fault == "error":
            raise OSError("private")
        user.IsWindow.return_value = True
        user.IsWindowEnabled.return_value = False
        return fault != "denied"

    user.PostMessageW.side_effect = request
    reply, pending = say("confirm")
    assert not pending and "closed" not in reply and "private" not in reply
    if fault == "dialog":
        assert "save prompt" in reply
    user.PostMessageW.assert_called_once()


@pytest.mark.parametrize(
    "text",
    [
        "close note",
        "close file explorer",
        "close terminal",
        "kill Notepad",
        "force close Notepad",
    ],
)
def test_close_never_matches_process_fragments_or_forces_apps(closing, text):
    say, user, _, _ = closing
    assert not say(text)[1]
    user.PostMessageW.assert_not_called()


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
    monkeypatch.setattr(layout.app_tracker, "desktop_active", lambda: True)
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


@pytest.fixture
def workspace(layout, monkeypatch):
    from ultron.server import saved_workspaces, window_layout

    monkeypatch.setattr(
        ultron_brain, "_modules", lambda: (window_layout, saved_workspaces)
    )
    return layout


def test_local_setup_lifecycle_no_implicit_replay(workspace):
    say, items, change, _ = workspace
    command = "Save my GEPER setup with VS Code on the left and Edge on the right"
    assert say(command)[1]
    say("cancel")
    assert "No saved" in say("list setups")[0]
    assert say(command)[1]
    assert "saved" in say("yes")[0]
    assert not say(command)[1]
    assert "VS Code" in say("show my GEPER setup")[0]
    assert "GEPER" in say("list my setups")[0]
    assert say("restore my GEPER setup")[1]
    say("cancel")
    change.assert_not_called()
    assert say("restore my GEPER setup")[1]
    assert "arranged" in say("yes")[0]
    assert change.call_count == 2
    assert say("delete my GEPER setup")[1]
    say("confirm")
    assert not say("restore my GEPER setup")[1]
    assert "GEPER" not in str(ultron_safety.recent_actions())


def test_restore_only_opens_previewed_missing_app(workspace, monkeypatch):
    say, items, change, _ = workspace
    assert say("save my Atlas setup with VS Code on the left and Edge on the right")[1]
    say("yes")
    missing = items.pop()
    launch = Mock(side_effect=lambda _: items.append(missing))
    monkeypatch.setattr(windows_apps.os, "startfile", launch, raising=False)
    preview, pending = say("restore Atlas setup")
    assert pending and "Launch edge" in preview and "Launch vs code" not in preview
    launch.assert_not_called()
    assert "arranged" in say("yes")[0]
    launch.assert_called_once_with("msedge")
    assert change.call_count == 2


def test_replay_declines_if_snapshot_or_running_windows_changed(workspace):
    say, items, change, _ = workspace
    assert say("save Atlas setup with VS Code on the left and Edge on the right")[1]
    say("yes")
    assert say("restore Atlas setup")[1]
    edge = items.pop()
    assert "changed" in say("yes")[0]
    items.append(edge)
    assert say("restore Atlas setup")[1]
    with ultron_safety.db() as con:
        con.execute("UPDATE workspaces SET lhs='notepad'")
    assert "changed" in say("yes")[0]
    change.assert_not_called()


@pytest.fixture
def workflow(desktop, monkeypatch):
    from ultron.server import voice_workflows, window_layout

    monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: True)
    monkeypatch.setattr(
        ultron_brain, "_modules", lambda: (pc_control, window_layout, voice_workflows)
    )
    return desktop


def test_five_step_workflow_is_editable_and_dry_run_does_nothing(workflow):
    from unittest.mock import call

    say, start, _ = workflow
    for name in ("notepad", "edge", "vs code", "paint", "calculator"):
        assert say("record workflow Review open " + name)[1]
        assert "saved" in say("yes")[0]
    assert say("edit workflow Review step 4 to open Chrome")[1]
    say("yes")
    plan, pending = say("dry run workflow Review")
    assert not pending and "Chrome" in plan and "paint" not in plan
    assert "Step 5" in plan
    start.assert_not_called()
    assert say("run workflow Review step 1")[1]
    say("cancel")
    start.assert_not_called()
    for step in range(1, 6):
        preview, pending = say(f"run workflow Review step {step}")
        assert pending and f"Step {step} of 5" in preview
        assert start.call_count == step - 1
        say("yes")
    assert start.call_args_list == [
        call(x) for x in ("notepad", "msedge", "code", "chrome", "calc")
    ]
    assert say("delete workflow Review")[1]
    say("yes")
    assert not say("run workflow Review")[1]


def test_workflow_rechecks_revision_and_permission(workflow, monkeypatch):
    from ultron.server import voice_workflows

    say, start, _ = workflow
    assert say("record workflow Atlas open Edge")[1]
    say("yes")
    assert say("run workflow Atlas")[1]
    edit = voice_workflows.run(
        "voice_workflow", {}, "edit workflow Atlas step 1 to open Notepad"
    )
    voice_workflows.execute("voice_workflow", edit["args"])
    assert "changed" in say("yes")[0]
    assert say("run workflow Atlas")[1]
    monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: False)
    assert "changed" in say("yes")[0]
    start.assert_not_called()


def test_workflow_rejects_freeform_input_and_arbitrary_steps(workflow):
    say, start, _ = workflow
    for text in (
        "type a phrase",
        "open an unknown application",
        "send mail",
        "read clipboard",
    ):
        assert not say("record workflow Atlas " + text)[1]
    assert "No workflows" in say("list workflows")[0]
    start.assert_not_called()


@pytest.fixture
def monitors(layout, monkeypatch):
    from ultron.server import display_layout

    displays = [
        display_layout.Display(4, 1, True, (0, 0, 1920, 1000)),
        display_layout.Display(5, 2, False, (-1681, -60, 1681, 970)),
    ]
    monkeypatch.setattr(display_layout, "displays", lambda: displays)
    return layout, displays


PAIR = "Put VS Code on the left and Edge on the right on "


@pytest.mark.parametrize("which", ["my second screen", "monitor 2", "display two"])
def test_secondary_layout_uses_explicit_work_area_and_separate_approval(
    monitors, which
):
    from unittest.mock import call

    (say, items, change, _), _displays = monitors
    prompt, pending = say(PAIR + which)
    assert pending and "display 2" in prompt and "1681" in prompt
    say("cancel")
    change.assert_not_called()
    assert say(PAIR + which)[1]
    assert "arranged" in say("yes")[0]
    assert change.call_args_list == [
        call(items[0], (-1681, -60, 840, 970)),
        call(items[1], (-841, -60, 841, 970)),
    ]


@pytest.mark.parametrize(
    "reason", ["removed", "work_area", "replaced", "lock", "disabled", "duplicate"]
)
def test_monitor_approval_rechecked(monitors, monkeypatch, reason):
    from dataclasses import replace

    from ultron.server import app_tracker

    (say, items, change, _), displays = monitors
    assert say(PAIR + "display 2")[1]
    if reason == "removed":
        displays.pop()
    if reason == "work_area":
        displays[1] = replace(displays[1], area=(10, 20, 500, 500))
    if reason == "replaced":
        displays[1] = replace(displays[1], handle=10)
    if reason == "lock":
        monkeypatch.setattr(app_tracker, "desktop_active", lambda: False)
    if reason == "disabled":
        monkeypatch.setattr(ultron_brain, "desktop_control_enabled", lambda: False)
    if reason == "duplicate":
        items.append(replace(items[1], hwnd=500))
    assert "arranged" not in say("yes")[0]
    change.assert_not_called()


def test_additional_monitor_requires_number_and_no_primary_fallback(monitors):
    from dataclasses import replace

    (say, _, change, _), displays = monitors
    displays.append(replace(displays[1], number=3, handle=6))
    for label in ["my second screen", "display five", "the projector"]:
        assert not say(PAIR + label)[1]
    change.assert_not_called()
    assert say(PAIR + "display three")[1]
    say("cancel")


def test_hot_unplug_stops_second_move_and_allows_new_review(monitors):
    (say, _, change, _), displays = monitors
    assert say(PAIR + "display 2")[1]
    change.side_effect = lambda *_: bool(displays.pop())
    assert "Stopped" in say("yes")[0]
    change.assert_called_once()
    change.side_effect = None
    assert say(PAIR + "display one")[1]
    assert "arranged" in say("confirm")[0]


@pytest.mark.skipif(windows_apps.os.name != "nt", reason="Windows User32 required")
def test_native_monitor_work_areas_are_readable_without_moving_windows():
    from ultron.server import display_layout

    displays = display_layout.displays()
    assert displays and sum(item.primary for item in displays) == 1
    for display in displays:
        assert display.handle and display.number > 0
        left, right = display.halves()
        assert left[0] + left[2] == right[0]
        assert left[2] + right[2] == display.area[2]


def test_display_enumeration_failure_never_changes_windows(monitors, monkeypatch):
    from ultron.server import display_layout

    (say, _, change, _), _displays = monitors
    assert say(PAIR + "display two")[1]
    monkeypatch.setattr(display_layout, "displays", Mock(side_effect=OSError))
    assert "changed" in say("yes")[0]
    assert not say(PAIR + "display two")[1]
    change.assert_not_called()


def test_stop_during_arrangement_prevents_the_next_move(monitors, monkeypatch):
    (say, _, change, _), _displays = monitors
    monkeypatch.setattr(ultron_brain, "_STOPPED", {})
    assert say(PAIR + "display two")[1]
    change.side_effect = lambda *_: ultron_brain.stop_session("apps") or True
    say("confirm")
    change.assert_called_once()
