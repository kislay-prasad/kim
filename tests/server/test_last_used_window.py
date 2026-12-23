"""With KIM's window in front, a command goes to the app used just before."""

import sys

import pytest

from ultron.server.voice_actions import pick_window


def window(title, minimised=False, overlay=False, hidden=False):
    return {
        "title": title,
        "minimised": minimised,
        "overlay": overlay,
        "hidden": hidden,
    }


def test_the_front_window_wins_when_it_is_not_kim():
    assert pick_window([window("Untitled - Notepad"), window("KIM")]) == (
        "Untitled - Notepad"
    )


def test_kim_in_front_means_the_app_just_behind_it():
    windows = [window("KIM"), window("Inbox - Chrome"), window("Untitled - Notepad")]
    assert pick_window(windows) == "Inbox - Chrome"


@pytest.mark.parametrize(
    "skipped",
    [
        window("Recording bar", overlay=True),
        window("Settings", hidden=True),
        window("Old document - Word", minimised=True),
        window("Program Manager"),
        window(""),
        window("Ultron - Microsoft Edge"),
    ],
)
def test_windows_nobody_is_using_are_passed_over(skipped):
    windows = [window("KIM"), skipped, window("Untitled - Notepad")]
    assert pick_window(windows) == "Untitled - Notepad"


def test_nothing_suitable_still_asks_which_app():
    assert pick_window([window("KIM"), window("Program Manager")]) == ""


def test_a_document_about_kim_is_still_your_document():
    windows = [window("KIM"), window("kim notes.txt - Notepad")]
    assert pick_window(windows) == "kim notes.txt - Notepad"


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 window list")
def test_windows_lists_real_windows():
    from ultron.server import desktop_control

    for found in desktop_control.top_windows():
        assert set(found) == {"title", "minimised", "overlay", "hidden"}
    assert isinstance(pick_window(desktop_control.top_windows()), str)
