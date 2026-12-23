"""Smoke test that the tmp_kim_home fixture works."""

from __future__ import annotations

from pathlib import Path

from kim.core import config as config_mod


def test_fixture_redirects_default_config_dir(tmp_kim_home: Path) -> None:
    assert config_mod.DEFAULT_CONFIG_DIR == tmp_kim_home
    assert tmp_kim_home.exists()
    assert (tmp_kim_home / ".state").exists()
    assert (tmp_kim_home / ".state" / "models").exists()


def test_fixture_redirects_config_path(tmp_kim_home: Path) -> None:
    assert config_mod.DEFAULT_CONFIG_PATH == tmp_kim_home / "config.toml"
