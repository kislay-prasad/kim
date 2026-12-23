"""Reviewed folder rename and move, on real temporary directories."""

import pytest

pytest.importorskip("fastapi")
from ultron.server import voice_files  # noqa: E402

from . import test_voice_files  # noqa: E402

home = test_voice_files.home
batch = test_voice_files.batch


@pytest.fixture
def folders(batch, tmp_path):
    say, _, _ = batch
    travel = tmp_path / "Documents" / "Travel"
    travel.mkdir()
    (travel / "ticket.txt").write_text("seat 4")
    return say, travel, tmp_path


def test_rename_previews_contents_waits_for_yes_and_undoes(folders):
    say, travel, root = folders
    heard, pending = say("Rename folder travel in Documents to Holiday")
    assert pending and "Documents/Travel" in heard.replace("\\", "/")
    assert "1 item" in heard
    say("cancel")
    assert travel.is_dir()
    say("rename folder Travel in Documents to Holiday")
    assert "Folder renamed" in say("yes")[0]
    renamed = root / "Documents" / "Holiday"
    assert (renamed / "ticket.txt").read_text() == "seat 4" and not travel.exists()
    assert say("undo folder change")[1]
    assert "Undid 1" in say("yes")[0]
    assert (travel / "ticket.txt").exists() and not renamed.exists()


def test_move_keeps_contents_and_undoes(folders):
    say, travel, root = folders
    assert say("move the folder Travel in Documents to Downloads")[1]
    assert "Folder moved" in say("yes")[0]
    assert (root / "Downloads" / "Travel" / "ticket.txt").exists()
    say("undo file change")
    assert "Undid 1" in say("yes")[0]
    assert travel.is_dir()


@pytest.mark.parametrize(
    "command",
    [
        "move folder Travel in Documents to Windows",
        "move folder Travel in Documents to Documents",
        "rename folder Documents in Documents to Old",
        "rename folder .. in Documents to Old",
        "rename folder Travel in Documents to CON",
        "rename folder Travel in Documents to my passwords",
        "rename folder Missing in Documents to Holiday",
        "rename folder Travel in System32 to Holiday",
    ],
)
def test_unsafe_or_unknown_targets_are_refused(folders, command):
    say, travel, _ = folders
    assert not say(command)[1]
    assert travel.is_dir()


def test_occupied_destination_is_never_overwritten(folders):
    say, travel, root = folders
    (root / "Downloads" / "Travel").mkdir()
    assert not say("move folder Travel in Documents to Downloads")[1]
    say("rename folder Travel in Documents to Holiday")
    (root / "Documents" / "Holiday").mkdir()
    assert "A folder already exists there" in say("yes")[0]
    assert travel.is_dir()


def test_folder_replaced_after_preview_is_left_alone(folders):
    say, travel, root = folders
    say("rename folder Travel in Documents to Holiday")
    travel.rename(root / "Other" / "Travel")
    travel.mkdir()
    assert "Nothing moved" in say("yes")[0]
    assert not (root / "Documents" / "Holiday").exists()


def test_folder_change_clears_the_numbered_file_list(folders):
    say, _, _ = folders
    say("rename folder Travel in Documents to Holiday")
    say("yes")
    assert not say("open file 1")[1]
    assert voice_files.lookup("files", 1) is None
