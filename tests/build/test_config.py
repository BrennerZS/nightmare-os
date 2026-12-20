from __future__ import annotations

import shutil

import pytest

from nightmare_build.config import DEFAULT_CONFIG, ConfigError, load_config


def test_defaults_match_the_brief():
    cfg = load_config()
    assert cfg.max_bytes == 5_000_000_000
    assert cfg.bootmodes == ("bios.syslinux", "uefi.grub")
    assert cfg.edition == "dev"
    assert cfg.tiers[0] == "base"
    assert cfg.install_dir == "nightmare"


def edit(tmp_path, old: str, new: str):
    text = DEFAULT_CONFIG.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "nightmare.conf"
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path


def test_config_must_keep_project_limit(tmp_path):
    with pytest.raises(ConfigError, match="project limit"):
        load_config(edit(tmp_path, "max_bytes = 5000000000", "max_bytes = 6000000000"), env={})


def test_env_override_only_lowers(tmp_path):
    assert load_config(env={"NM_MAX_BYTES": "4000000000"}).max_bytes == 4_000_000_000
    with pytest.raises(ConfigError, match="RAISE"):
        load_config(env={"NM_MAX_BYTES": "5000000001"})
    with pytest.raises(ConfigError):
        load_config(env={"NM_MAX_BYTES": "abc"})
    with pytest.raises(ConfigError):
        load_config(env={"NM_MAX_BYTES": "0"})


def test_grub_and_systemd_boot_cannot_be_combined(tmp_path):
    path = edit(tmp_path, "bootmodes = bios.syslinux,uefi.grub", "bootmodes = uefi.grub,uefi.systemd-boot")
    with pytest.raises(ConfigError, match="cannot be combined"):
        load_config(path, env={})


def test_unknown_bootmode_and_bad_names(tmp_path):
    with pytest.raises(ConfigError):
        load_config(edit(tmp_path, "bootmodes = bios.syslinux,uefi.grub", "bootmodes = bios.lilo"), env={})
    with pytest.raises(ConfigError, match="install_dir"):
        load_config(edit(tmp_path, "install_dir = nightmare", "install_dir = Night-Mare"), env={})
    with pytest.raises(ConfigError, match="label_prefix"):
        load_config(edit(tmp_path, "label_prefix = NIGHTMARE", "label_prefix = night mare"), env={})


def test_env_edition_tiers_and_modes():
    cfg = load_config(env={"NM_EDITION": "production", "NM_PRODUCTION_MODE": "individual", "NM_TIERS": "security-core, security-core ,base"})
    assert cfg.edition == "production"
    assert cfg.production_mode == "individual"
    assert cfg.tiers == ("base", "security-core")
    with pytest.raises(ConfigError):
        load_config(env={"NM_EDITION": "server"})
    with pytest.raises(ConfigError):
        load_config(env={"NM_TIERS": "Bad Tier"})


def test_missing_file_and_missing_key(tmp_path):
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(tmp_path / "none.conf", env={})
    broken = tmp_path / "x.conf"
    shutil.copy(DEFAULT_CONFIG, broken)
    broken.write_text(broken.read_text(encoding="utf-8").replace("publisher", "publisherX"), encoding="utf-8")
    with pytest.raises(ConfigError, match="missing"):
        load_config(broken, env={})
