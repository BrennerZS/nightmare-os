"""The real repository, assembled and checked end to end (no mocks, no network)."""

from __future__ import annotations

import json
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from nightmare_build import config as cfgmod
from nightmare_build.profile import assemble, validate_profile


def build(repo: Path, out: Path, **env):
    cfg = cfgmod.load_config(repo / "config" / "nightmare.conf", env=env)
    return cfg, assemble(repo, out, cfg, date="20261221")


@pytest.fixture(scope="module")
def dev(repo: Path, tmp_path_factory):
    out = tmp_path_factory.mktemp("dev") / "profile"
    cfg, res = build(repo, out, NM_EDITION="dev")
    return out, cfg, res


def test_dev_profile_has_no_findings(dev):
    _, _, res = dev
    assert [str(f) for f in res.findings] == []


def test_dev_profile_contains_what_the_brief_requires(dev):
    out, _, _ = dev
    airootfs = out / "airootfs"
    info = json.loads((airootfs / "usr/share/nightmare/build-info.json").read_text())
    assert info["first_access"]["user"] == "Secret" and info["first_access"]["password"] == "Legion"
    assert "PLANNED / NOT INSTALLED" in info["ai"]
    first = json.loads((airootfs / "usr/share/nightmare/first-access.json").read_text())
    assert first["user"] == "Secret" and first["password_hash"].startswith("$6$") and first["public_password"] == "Legion"
    shadow = (airootfs / "etc/shadow").read_text().splitlines()
    assert shadow[0].startswith("root:!") and shadow[1].startswith("Secret:$6$") and shadow[1].split(":")[2] != "0"
    # Owner decision: Secret is always usable (nm-admin, GID 931); a password change is only recommended.
    assert "Secret:x:1000:931:" in (airootfs / "etc/passwd").read_text()
    assert "Secret" in (airootfs / "etc/ssh/sshd_config.d/10-nightmare.conf").read_text()  # DenyUsers


def test_no_autologin_passwordless_sudo_or_planted_keys_anywhere(dev):
    out, _, _ = dev
    for path in out.rglob("*"):
        if not path.is_file() or path.stat().st_size > 1_000_000:
            continue
        assert path.name not in {"authorized_keys", "authorized_keys2"}, path
        active = [ln.lower() for ln in path.read_text(errors="ignore").splitlines() if not ln.lstrip().startswith("#")]
        for ln in active:
            if "etc/systemd" in str(path) or "etc/issue" in str(path):  # the finalizer's own guard mentions the flag
                assert "--autologin" not in ln and "autologin=" not in ln, (path, ln)
            assert "nopasswd" not in ln, (path, ln)
            assert "ssh-rsa" not in ln and "ssh-ed25519" not in ln, (path, ln)


def test_ai_packages_are_absent_from_the_package_list(dev):
    out, _, _ = dev
    names = {ln.split("#")[0].strip() for ln in (out / "packages.x86_64").read_text().splitlines() if ln.strip() and not ln.startswith("#")}
    for banned in ("ollama", "llama.cpp", "python-torch", "python-transformers", "openai", "tensorflow"):
        assert banned not in names
    assert "blackarch-keyring" in names and "networkmanager" in names
    assert not any(n in names for n in ("blackarch", "blackarch-officials-full", "kali-linux"))  # no Full edition as base


def test_profiledef_declares_boot_modes_and_permissions(dev):
    out, _, _ = dev
    text = (out / "profiledef.sh").read_text()
    assert "bios.syslinux" in text and "uefi.grub" in text
    assert "vt.default_red=" in text or "nightmare.edition=dev" in text
    assert '["/usr/lib/nightmare/pam-apply"]="0:0:755"' in text


def test_individual_production_credentials_live_outside_the_image(repo: Path, tmp_path: Path):
    out = tmp_path / "profile"
    cfg = cfgmod.load_config(repo / "config" / "nightmare.conf", env={"NM_EDITION": "production", "NM_PRODUCTION_MODE": "individual"})
    res = assemble(repo, out, cfg, date="20261221", credentials_out=tmp_path / "creds.txt")
    assert res.errors == []
    password = [ln for ln in (tmp_path / "creds.txt").read_text().splitlines() if ln.startswith("password:")][0].split(": ", 1)[1]
    assert stat.S_IMODE((tmp_path / "creds.txt").stat().st_mode) == 0o600
    for path in out.rglob("*"):
        if path.is_file():
            assert password not in path.read_text(errors="ignore"), path
    assert "Legion" not in (out / "airootfs/usr/share/nightmare/build-info.json").read_text()


def test_wizard_production_has_no_default_account_at_all(repo: Path, tmp_path: Path):
    out = tmp_path / "profile"
    cfg = cfgmod.load_config(repo / "config" / "nightmare.conf", env={"NM_EDITION": "production", "NM_PRODUCTION_MODE": "wizard"})
    res = assemble(repo, out, cfg, date="20261221")
    assert res.errors == []
    assert not (out / "airootfs/usr/share/nightmare/first-access.json").exists()
    assert (out / "airootfs/etc/passwd").read_text().strip().count("\n") == 0  # only root
    text = "\n".join(p.read_text(errors="ignore") for p in out.rglob("*") if p.is_file() and p.stat().st_size < 1_000_000)
    assert "Legion" not in text


def test_assembling_twice_is_reproducible(repo: Path, tmp_path: Path):
    cfg = cfgmod.load_config(repo / "config" / "nightmare.conf", env={"NM_EDITION": "dev"})
    a, b = tmp_path / "a", tmp_path / "b"
    assemble(repo, a, cfg, date="20261221")
    assemble(repo, b, cfg, date="20261221")
    files = lambda root: {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file() and p.name != "build-info.json"}
    assert files(a) == files(b)


def test_a_tampered_profile_is_rejected(dev, repo: Path, tmp_path: Path):
    out, cfg, _ = dev
    copy = tmp_path / "copy"
    shutil.copytree(out, copy)
    (copy / "airootfs/etc/shadow").write_text("root:!*:19000::::::\nSecret::0:0:99999:7:::\n")
    codes = {f.code for f in validate_profile(copy, cfg)}
    assert "shadow" in codes


# ---- the shipped config files against the real tools --------------------------------------


@pytest.mark.skipif(not shutil.which("nft"), reason="nft not installed")
def test_nftables_ruleset_parses_and_is_default_deny(repo: Path):
    f = repo / "core/airootfs/etc/nightmare/nftables.nft"
    assert subprocess.run(["nft", "-c", "-f", str(f)], capture_output=True, text=True).returncode == 0
    text = f.read_text()
    assert "policy drop" in text and "ct state established,related accept" in text


@pytest.mark.skipif(not shutil.which("grub-script-check"), reason="grub-script-check not installed")
@pytest.mark.parametrize("name", ["grub.cfg", "loopback.cfg"])
def test_grub_configs_have_valid_syntax(repo: Path, name: str, tmp_path: Path):
    text = (repo / "boot/grub" / name).read_text()
    for key, value in {"%ARCHISO_LABEL%": "NIGHTMARE_202612", "%INSTALL_DIR%": "arch", "%ARCH%": "x86_64", "%KERNEL_PARAMS%": "nightmare.edition=dev", "%ARCHISO_UUID%": "2026-12-21-00-00-00-00", "%ARCHISO_SEARCH_FILENAME%": "/boot/x"}.items():
        text = text.replace(key, value)
    assert "%" not in text.replace("%%", "")
    f = tmp_path / name
    f.write_text(text)
    proc = subprocess.run(["grub-script-check", str(f)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck not installed")
def test_all_shell_scripts_pass_shellcheck(repo: Path):
    scripts = [p for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts and p.suffix in ("", ".sh") and p.read_bytes()[:20].startswith((b"#!/usr/bin/env bash", b"#!/bin/bash", b"#!/usr/bin/bash"))]
    assert len(scripts) >= 3
    proc = subprocess.run(["shellcheck", "-x", *map(str, scripts)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout


def test_every_boot_asset_grub_cfg_names_ends_up_in_the_profile(dev):
    out, _, _ = dev
    assert (out / "grub/themes/nightmare/theme.txt").is_file()
    assert (out / "grub/fonts/nightmare-regular.pf2").is_file() and (out / "syslinux/splash.png").is_file()
    assert (out / "airootfs/usr/share/plymouth/themes/nightmare/nightmare.script").is_file()


def test_validator_flags_a_missing_theme(dev, tmp_path: Path):
    out, cfg, _ = dev
    copy = tmp_path / "copy"
    shutil.copytree(out, copy)
    (copy / "grub/themes/nightmare/theme.txt").unlink()
    assert "boot-assets" in {f.code for f in validate_profile(copy, cfg)}
