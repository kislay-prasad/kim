"""Data and settings saved under the old product name are still found."""

from kim import legacy
from kim.core import paths


def _home(monkeypatch, tmp_path):
    for name in ("KIM_HOME", "OPENJARVIS_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(paths.Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path.resolve()


def test_new_install_uses_the_kim_folder(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    assert paths.get_config_dir() == home / ".kim"


def test_an_existing_folder_is_kept(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    (home / ".openjarvis").mkdir()
    assert paths.get_config_dir() == home / ".openjarvis"
    (home / ".kim").mkdir()
    assert paths.get_config_dir() == home / ".kim"


def test_saved_files_are_found_under_their_old_names(tmp_path):
    assert legacy.data_file(tmp_path, "kim.db") == tmp_path / "kim.db"
    (tmp_path / "ultron.db").write_text("saved")
    assert legacy.data_file(tmp_path, "kim.db") == tmp_path / "ultron.db"


def test_old_environment_settings_apply_without_overriding(monkeypatch):
    env = {"OPENJARVIS_HOME": "/old", "ULTRON_NUM_CTX": "1", "KIM_NUM_CTX": "2"}
    legacy.carry_environment(env)
    assert env["KIM_HOME"] == "/old"
    assert env["KIM_NUM_CTX"] == "2"


def test_old_names_in_a_saved_config_still_resolve():
    text = 'default_agent = "ultron"\npersona = "openjarvis"\nurl = "x-ultron"\n'
    assert legacy.current_config(text) == (
        'default_agent = "kim"\npersona = "kim"\nurl = "x-ultron"\n'
    )
