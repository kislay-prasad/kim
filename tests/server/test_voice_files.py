"""File commands exercise real temporary directories and a fake shell."""

import os
from unittest.mock import Mock

import pytest

pytest.importorskip("fastapi")
from ultron.server import assistant_tools, ultron_brain, ultron_safety, voice_files  # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_files, "_HOME", tmp_path)
    monkeypatch.setattr(voice_files, "_recent", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "test.db")
    start = Mock()
    monkeypatch.setattr(voice_files.os, "startfile", start, raising=False)

    def fail(*args):
        pytest.fail("No provider should receive this turn")

    monkeypatch.setattr(ultron_brain, "_local", fail)
    monkeypatch.setattr(ultron_brain, "_chat_stream", fail)
    monkeypatch.setattr(ultron_brain, "_prefetch", fail)
    for name in ("Documents", "Downloads", "Other"):
        (tmp_path / name).mkdir()
    file = tmp_path / "Documents" / "report.txt"
    file.write_text("initial")

    def say(text, conv="files"):
        return ultron_brain.reply(
            conv, [{"role": "user", "content": text}], local_only=False
        )

    return say, file, start


def test_file_preview_and_approval_is_session_scoped(home):
    say, file, start = home
    assert "report.txt" in say("Hey Kim, find files named report in Documents")[0]
    assert not say("open file 1", "other")[1]
    assert not say("open file 0")[1]
    assert say("open file one")[1]
    say("cancel")
    start.assert_not_called()
    assert say("open file 1")[1]
    assert "Asked Windows" in say("yes")[0]
    start.assert_called_once_with(str(file))
    assert "report.txt" not in str(ultron_safety.recent_actions())
    assert not voice_files.matches("open file explorer")


def test_changed_or_expired_file_refused(home):
    say, file, start = home
    say("find txt files in documents")
    assert say("open file 1")[1]
    file.write_text("different contents")
    assert "changed" in say("yes")[0]
    start.assert_not_called()
    say("find files in documents")
    voice_files._recent["files"] = (0, voice_files._recent["files"][1])
    assert not say("open file 1")[1]


def test_no_overwrite_and_no_unknown_destination(home, tmp_path):
    say, file, _ = home
    say("find files in Documents")
    assert not say("move file 1 to Other")[1]
    assert say("move file 1 to Downloads")[1]
    dest = tmp_path / "Downloads" / file.name
    dest.write_text("existing")
    assert "already exists" in say("confirm")[0]
    assert dest.read_text() == "existing" and file.exists()


def test_only_visible_regular_files_in_named_roots(home, tmp_path):
    say, file, _ = home
    for leaf in (".hidden", "credentials.txt", "passwords.pdf", "local.env.dev"):
        (file.parent / leaf).write_text("fixture")
    assert voice_files.find_files(folder="Other") == []
    assert [f.path for f in voice_files.find_files(folder="Documents")] == [file]
    assert "Choose" in say("find files in Other")[0]


def test_skip_linked_files_and_directories(home, tmp_path):
    _, file, _ = home
    outside = tmp_path / "Other" / "private.txt"
    outside.write_text("private")
    try:
        (file.parent / "dir").symlink_to(outside.parent, target_is_directory=True)
        (file.parent / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("Creating symbolic links unavailable")
    assert [f.path for f in voice_files.find_files(folder="Documents")] == [file]


def test_skip_hardlinks(home, tmp_path):
    _, file, _ = home
    (tmp_path / "Other" / "copy.txt").hardlink_to(file)
    assert not voice_files.find_files(folder="Documents")


@pytest.mark.skipif(os.name != "nt", reason="Windows rename semantics")
def test_windows_move_only_after_confirmation(home, tmp_path):
    say, file, _ = home
    say("find files in Documents")
    assert say("move file one to Downloads")[1]
    assert file.exists()
    assert "File moved" in say("yes")[0]
    assert not file.exists()
    assert (tmp_path / "Downloads" / file.name).read_text() == "initial"


def test_compare_requires_consent_and_excludes_log(home, monkeypatch):
    say, file, start = home
    file.write_text("Contract\nPrice 20\n")
    other = file.with_name("second.md")
    other.write_text("Contract\nPrice 30\n")
    say("find files in documents")
    with monkeypatch.context() as patch:
        patch.setattr(voice_files, "_read_lines", lambda _: pytest.fail("early read"))
        assert say("compare file one with file two")[1]
        say("cancel")
    assert say("compare files 1 and 2")[1]
    result = say("yes")[0]
    assert "Changed sections: 1" in result and "line 2" in result
    assert "Price 20" in result and "Price 30" in result and "Contract" not in result
    assert "Price" not in str(ultron_safety.recent_actions())
    start.assert_not_called()


def test_comparison_rejects_replacement_and_unsafe_content(home):
    say, file, _ = home
    second = file.with_name("second.txt")
    second.write_text("version two")
    say("find files in documents")
    assert not say("compare file 1 with file 1")[1]
    assert say("compare files 1 and 2")[1]
    second.write_text("different")
    assert "changed" in say("yes")[0]
    for content in (b"\xff", b"abc\0", b"word\n" * 501, b"password: hunter2"):
        second.write_bytes(content)
        say("find files in Documents")
        assert say("compare files 1 and 2")[1]
        assert "Cannot compare" in say("yes")[0]


def test_comparison_reports_limits_and_normalization(home):
    say, file, _ = home
    second = file.with_name("second.txt")
    for content, expected in (
        (b"initial\r\n", "lines match"),
        (b"x" * 2000, "omitted"),
    ):
        second.write_bytes(content)
        say("find files in documents")
        assert say("compare files 1 and 2")[1]
        assert expected in say("yes")[0]
    second.write_bytes(b"x" * 65537)
    say("find files in documents")
    assert not say("compare files 1 and 2")[1]


@pytest.fixture
def batch(home, monkeypatch):
    say, file, _ = home
    monkeypatch.setattr(voice_files, "_history", {})
    if os.name != "nt":

        def simulate(source, target):
            assert not target.exists()
            source.rename(target)

        monkeypatch.setattr(voice_files, "_rename", simulate)
    second = file.with_name("budget.txt")
    second.write_text("budget")
    say("find files in Documents")
    return say, file, second


def test_batch_preview_move_rename_and_reverse_in_order(batch, tmp_path):
    say, file, second = batch
    preview, pending = say("rename listed files with prefix May")
    assert pending and "May-report.txt" in preview and "May-budget.txt" in preview
    say("cancel")
    assert file.exists() and second.exists()
    assert say("rename listed files with prefix May")[1]
    assert "Applied 2" in say("yes")[0]
    assert not file.exists() and not second.exists()
    assert not say("undo file batch", "other")[1]
    say("find files in Documents")
    assert say("move listed files to Downloads")[1]
    assert "Applied 2" in say("yes")[0]
    moved = tmp_path / "Downloads" / "May-report.txt"
    assert moved.read_text() == "initial"
    assert say("undo file batch")[1]
    say("cancel")
    assert moved.exists()
    for _ in range(2):
        assert say("undo last file batch")[1]
        assert "Undid 2" in say("yes")[0]
    assert file.read_text() == "initial" and second.read_text() == "budget"
    assert not say("undo file batch")[1]
    assert "budget.txt" not in str(ultron_safety.recent_actions())


def test_batch_blocks_collisions_outside_and_changes(batch, tmp_path):
    say, file, second = batch
    assert not say("move listed files to Windows")[1]
    assert not say("rename listed files with prefix ../May")[1]
    assert say("move listed files to Downloads")[1]
    conflict = tmp_path / "Downloads" / file.name
    conflict.write_text("existing")
    assert "Nothing moved" in say("yes")[0]
    assert file.exists() and second.exists() and conflict.read_text() == "existing"
    assert say("rename listed files with prefix May")[1]
    second.write_text("edited")
    assert "Nothing moved" in say("yes")[0]
    assert not say("undo file batch")[1]
    nested = file.parent / "nested"
    nested.mkdir()
    (nested / second.name).write_text("extra")
    say("find files in Documents")
    assert "same destination" in say("move listed files to Downloads")[0]


def test_batch_keeps_undo_for_partial_progress(batch, monkeypatch):
    say, file, second = batch
    rename = voice_files._rename
    calls = []

    def fail_second(source, target):
        if calls:
            raise PermissionError
        calls.append(source)
        rename(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(voice_files, "_rename", fail_second)
        assert say("move listed files to Downloads")[1]
        assert "Stopped after 1 of 2" in say("yes")[0]
    assert say("undo file batch")[1]
    assert "Undid 1" in say("yes")[0]
    assert file.exists() and second.exists()


def test_undo_refuses_changed_file_and_expiry(batch, tmp_path):
    say, file, _ = batch
    assert say("move listed files to Downloads")[1]
    say("yes")
    assert say("undo file batch")[1]
    (tmp_path / "Downloads" / file.name).write_text("changed after approval")
    assert "Nothing moved" in say("yes")[0]
    assert not file.exists()
    voice_files._history["files"] = (0, voice_files._history["files"][1])
    assert not say("undo file batch")[1]


def test_session_stop_halts_batch_and_forgets_paths(batch, monkeypatch):
    say, file, second = batch
    rename = voice_files._rename

    def stop_after_first(source, target):
        rename(source, target)
        voice_files.clear("files")

    monkeypatch.setattr(voice_files, "_rename", stop_after_first)
    assert say("move listed files to Downloads")[1]
    assert "Session stopped after 1" in say("yes")[0]
    assert file.exists() != second.exists()
    assert not say("undo file batch")[1]
