"""Profile assembler and validator, exercised on a small fake repository tree."""

from __future__ import annotations

import dataclasses
import os
import shutil
import stat

import pytest

from nightmare_build import profile as pf
from nightmare_build.packages import PackageListError
from nightmare_build.config import load_config

DATE = "20261220"


def put(path, text="", mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mode is not None:
        path.chmod(mode)
    return path


@pytest.fixture
def fake_repo(repo, tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(repo / "packages", root / "packages")
    put(root / "core" / "pacman.conf", "[options]\nArchitecture = auto\n")
    put(root / "core" / "airootfs" / "etc" / "hostname", "nightmare\n")
    put(root / "core" / "airootfs" / "etc" / "os-note.in", "@NM_PRODUCT@ @NM_ISO_VERSION@ @NM_EDITION_LABEL@\n")
    put(root / "core" / "airootfs" / "usr" / "local" / "bin" / "hello", "#!/usr/bin/env bash\necho hi\n", 0o755)
    put(root / "core" / "permissions.txt", "/usr/local/bin/hello 0:0:755\n/root 0:0:750\n")
    put(root / "core" / "airootfs" / "root" / ".keep", "")
    put(root / "boot" / "grub" / "grub.cfg", "set timeout=5\n")
    put(root / "boot" / "grub" / "loopback.cfg", "set timeout=5\n")
    put(root / "boot" / "syslinux" / "syslinux.cfg", "DEFAULT nightmare\n")
    return root


@pytest.fixture
def cfg():
    return load_config(env={})


def assemble(root, tmp_path, cfg, name="out", **kw):
    return pf.assemble(root, tmp_path / name, cfg, version="0.1.0-dev", date=DATE, **kw)


def errors(result):
    return [str(f) for f in result.errors]


def test_assemble_dev_profile_is_valid(fake_repo, tmp_path, cfg):
    res = assemble(fake_repo, tmp_path, cfg)
    assert errors(res) == []
    out = res.out_dir
    assert res.iso_version == f"0.1.0-dev.{DATE}" and res.iso_label == "NIGHTMARE_202612"
    for name in ("profiledef.sh", "packages.x86_64", "pacman.conf", pf.MARKER):
        assert (out / name).is_file()
    assert (out / "airootfs/etc/os-note").read_text() == f"NIGHTMARE OS 0.1.0-dev.{DATE} DEV EDITION\n"
    assert not (out / "airootfs/etc/os-note.in").exists()
    assert (out / "airootfs/root/.keep").exists()


def test_profiledef_parses_in_bash_and_has_expected_values(fake_repo, tmp_path, cfg):
    res = assemble(fake_repo, tmp_path, cfg)
    parsed = pf.read_profiledef(res.out_dir / "profiledef.sh")
    s, a, m = parsed["scalars"], parsed["arrays"], parsed["perms"]
    assert s["iso_name"] == "nightmare-os" and s["install_dir"] == "nightmare" and s["arch"] == "x86_64"
    assert a["bootmodes"] == ["bios.syslinux", "uefi.grub"]
    assert a["airootfs_image_tool_options"][:2] == ["-comp", "xz"]
    assert m["/etc/shadow"] == "0:0:400" and m["/usr/local/bin/hello"] == "0:0:755" and m["/root"] == "0:0:750"
    assert "nightmare.edition=dev" in s["kernel_params_x86_64"]


def test_dev_edition_accounts(fake_repo, tmp_path, cfg):
    out = assemble(fake_repo, tmp_path, cfg).out_dir
    shadow = (out / "airootfs/etc/shadow").read_text().splitlines()
    passwd = (out / "airootfs/etc/passwd").read_text().splitlines()
    assert shadow[0].startswith("root:!*:")  # root locked
    secret = shadow[1].split(":")
    assert secret[0] == "Secret" and secret[1].startswith("$6$") and secret[2] == "0"  # lastchg 0 forces change
    assert "Legion" not in "".join(shadow)  # only the hash is stored
    assert passwd[1].startswith("Secret:x:1000:939:")
    info = (out / "airootfs/usr/share/nightmare/build-info.json").read_text()
    assert '"password": "Legion"' in info and "Never use them for remote access" in info


def test_production_wizard_has_no_account_and_no_dev_secret(fake_repo, tmp_path, cfg):
    prod = dataclasses.replace(cfg, edition="production")
    res = assemble(fake_repo, tmp_path, prod)
    assert errors(res) == []
    shadow = (res.out_dir / "airootfs/etc/shadow").read_text().splitlines()
    assert len(shadow) == 1 and shadow[0].startswith("root:!*:")
    for path in res.out_dir.rglob("*"):
        if path.is_file():
            assert b"Legion" not in path.read_bytes(), path
    assert '"kind": "first-run-wizard"' in (res.out_dir / "airootfs/usr/share/nightmare/build-info.json").read_text()


def test_production_individual_credentials_stay_outside_the_image(fake_repo, tmp_path, cfg):
    prod = dataclasses.replace(cfg, edition="production", production_mode="individual")
    res = assemble(fake_repo, tmp_path, prod)
    assert errors(res) == []
    assert res.credentials_file and res.credentials_file.parent == tmp_path
    assert stat.S_IMODE(res.credentials_file.stat().st_mode) == 0o600
    password = [l for l in res.credentials_file.read_text().splitlines() if l.startswith("password:")][0].split(": ", 1)[1]
    for path in res.out_dir.rglob("*"):
        if path.is_file():
            assert password.encode() not in path.read_bytes(), path
    assert (res.out_dir / "airootfs/etc/shadow").read_text().splitlines()[1].startswith("owner:$6$")


def test_unknown_placeholder_is_an_error(fake_repo, tmp_path, cfg):
    put(fake_repo / "core" / "airootfs" / "etc" / "bad.in", "@NM_NOPE@\n")
    with pytest.raises(pf.ProfileError, match="unknown template placeholder"):
        assemble(fake_repo, tmp_path, cfg)


def test_two_layers_may_not_provide_the_same_file(fake_repo, tmp_path, cfg):
    put(fake_repo / "auth" / "airootfs" / "etc" / "hostname", "other\n")
    with pytest.raises(pf.ProfileError, match="provided by layers"):
        assemble(fake_repo, tmp_path, cfg)


def test_generated_files_cannot_be_provided_by_layers(fake_repo, tmp_path, cfg):
    put(fake_repo / "core" / "airootfs" / "etc" / "shadow", "root::0:::::::\n")
    with pytest.raises(pf.ProfileError, match="generated by the assembler"):
        assemble(fake_repo, tmp_path, cfg)


def test_shebang_without_permission_entry_is_an_error(fake_repo, tmp_path, cfg):
    put(fake_repo / "core" / "airootfs" / "usr" / "local" / "bin" / "tool", "#!/bin/sh\ntrue\n")
    res = assemble(fake_repo, tmp_path, cfg)
    assert any("[exec-bit]" in e and "/usr/local/bin/tool" in e for e in errors(res))


def test_permission_entry_for_missing_file_is_an_error(fake_repo, tmp_path, cfg):
    with open(fake_repo / "core" / "permissions.txt", "a", encoding="utf-8") as fh:
        fh.write("/usr/local/bin/ghost 0:0:755\n")
    res = assemble(fake_repo, tmp_path, cfg)
    assert any("ghost" in e and "not present" in e for e in errors(res))


@pytest.mark.parametrize("line", ["relative/path 0:0:755", "/ok 0:0", "/ok 0:0:999", "/has space 0:0:755", '/q"uote 0:0:755', "/ok 0:0:755 extra"])
def test_bad_permission_lines_are_rejected(fake_repo, tmp_path, cfg, line):
    (fake_repo / "core" / "permissions.txt").write_text(line + "\n", encoding="utf-8")
    with pytest.raises(pf.ProfileError):
        assemble(fake_repo, tmp_path, cfg)


def test_duplicate_permission_entries_are_rejected(fake_repo, tmp_path, cfg):
    put(fake_repo / "auth" / "permissions.txt", "/root 0:0:700\n")
    with pytest.raises(pf.ProfileError, match="more than one layer"):
        assemble(fake_repo, tmp_path, cfg)


def test_autologin_is_an_error(fake_repo, tmp_path, cfg):
    put(fake_repo / "core" / "airootfs" / "etc" / "systemd" / "system" / "getty@tty1.service.d" / "autologin.conf",
        "[Service]\nExecStart=\nExecStart=-/sbin/agetty --autologin root --noclear %I $TERM\n")
    assert any("[autologin]" in e for e in errors(assemble(fake_repo, tmp_path, cfg)))


def test_ssh_root_and_password_login_are_errors(fake_repo, tmp_path, cfg):
    put(fake_repo / "core" / "airootfs" / "etc" / "ssh" / "sshd_config.d" / "10.conf", "PermitRootLogin yes\nPasswordAuthentication yes\n")
    found = errors(assemble(fake_repo, tmp_path, cfg))
    assert any("allows root login" in e for e in found) and any("allows password authentication" in e for e in found)


def test_sshd_enabled_by_default_is_an_error(fake_repo, tmp_path, cfg):
    wants = fake_repo / "core" / "airootfs" / "etc" / "systemd" / "system" / "multi-user.target.wants"
    wants.mkdir(parents=True)
    os.symlink("/usr/lib/systemd/system/sshd.service", wants / "sshd.service")
    assert any("sshd.service is enabled" in e for e in errors(assemble(fake_repo, tmp_path, cfg)))


def test_hook_without_marker_is_an_error_and_with_marker_is_fine(fake_repo, tmp_path, cfg):
    hooks = fake_repo / "core" / "airootfs" / "etc" / "pacman.d" / "hooks"
    put(hooks / "a.hook", "[Trigger]\nOperation = Install\nType = Package\nTarget = *\n[Action]\nExec = /bin/true\n")
    assert any("[hook-marker]" in e for e in errors(assemble(fake_repo, tmp_path, cfg, name="o1")))
    put(hooks / "a.hook", "# remove from airootfs!\n[Trigger]\nOperation = Install\nType = Package\nTarget = *\n[Action]\nExec = /bin/true\n")
    assert errors(assemble(fake_repo, tmp_path, cfg, name="o2")) == []


def test_refuses_to_wipe_foreign_directories(fake_repo, tmp_path, cfg):
    foreign = tmp_path / "precious"
    foreign.mkdir()
    (foreign / "data.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(pf.ProfileError, match="refusing to delete"):
        pf.assemble(fake_repo, foreign, cfg, date=DATE)
    assert (foreign / "data.txt").read_text() == "keep"


def test_reassembly_replaces_only_marked_output(fake_repo, tmp_path, cfg):
    first = assemble(fake_repo, tmp_path, cfg)
    stale = first.out_dir / "airootfs" / "stale.txt"
    stale.write_text("old", encoding="utf-8")
    second = assemble(fake_repo, tmp_path, cfg)
    assert not stale.exists() and errors(second) == []


@pytest.mark.parametrize("where", ["root", "layer"])
def test_dangerous_output_locations_are_refused(fake_repo, tmp_path, cfg, where):
    target = fake_repo if where == "root" else fake_repo / "core" / "airootfs" / "x"
    with pytest.raises(pf.ProfileError):
        pf.assemble(fake_repo, target, cfg, date=DATE)
    with pytest.raises(pf.ProfileError):
        pf.assemble(fake_repo, fake_repo.anchor and __import__("pathlib").Path(fake_repo.anchor), cfg, date=DATE)


def test_bad_date(fake_repo, tmp_path, cfg):
    with pytest.raises(pf.ProfileError, match="YYYYMMDD"):
        pf.assemble(fake_repo, tmp_path / "o", cfg, date="2026-12-20")


def test_missing_boot_files_are_reported(fake_repo, tmp_path, cfg):
    (fake_repo / "boot" / "grub" / "grub.cfg").unlink()
    assert any("grub/grub.cfg" in e for e in errors(assemble(fake_repo, tmp_path, cfg)))


def test_unrendered_placeholder_leak_is_caught_by_validator(fake_repo, tmp_path, cfg):
    res = assemble(fake_repo, tmp_path, cfg)
    (res.out_dir / "airootfs" / "etc" / "leak").write_text("hello @NM_VERSION@\n", encoding="utf-8")
    findings = [str(f) for f in pf.validate_profile(res.out_dir, cfg) if f.level == "error"]
    assert any("[placeholder]" in f for f in findings)


def test_validator_catches_hand_edited_shadow(fake_repo, tmp_path, cfg):
    res = assemble(fake_repo, tmp_path, cfg)
    shadow = res.out_dir / "airootfs" / "etc" / "shadow"
    shadow.write_text("root::0:::::::\nSecret:$6$x$y:12345:0:99999:7:::\n", encoding="utf-8")
    found = [str(f) for f in pf.validate_profile(res.out_dir, cfg) if f.level == "error"]
    assert any("EMPTY password" in f for f in found)
    assert any("root must stay locked" in f for f in found)
    assert any("lastchg must be 0" in f for f in found)


def test_validator_catches_second_uid0_account(fake_repo, tmp_path, cfg):
    res = assemble(fake_repo, tmp_path, cfg)
    with open(res.out_dir / "airootfs" / "etc" / "passwd", "a", encoding="utf-8") as fh:
        fh.write("toor:x:0:0::/root:/bin/bash\n")
    assert any("UID 0" in str(f) for f in pf.validate_profile(res.out_dir, cfg))


def test_forbidden_ai_package_blocks_assembly(fake_repo, tmp_path, cfg):
    with open(fake_repo / "packages" / "tiers" / "development-core.txt", "a", encoding="utf-8") as fh:
        fh.write("ollama\n")
    with pytest.raises(PackageListError):
        pf.assemble(fake_repo, tmp_path / "o", dataclasses.replace(cfg, tiers=("base", "development-core")), date=DATE)


def test_python_packages_are_copied_without_bytecode(fake_repo, tmp_path, cfg):
    put(fake_repo / "identity" / "src" / "nightmare_identity" / "__init__.py", "X = 1\n")
    put(fake_repo / "identity" / "src" / "nightmare_identity" / "mod.py", "Y = 2\n")
    put(fake_repo / "identity" / "src" / "nightmare_identity" / "__pycache__" / "mod.cpython-313.pyc", "junk")
    res = assemble(fake_repo, tmp_path, cfg)
    base = res.out_dir / "airootfs" / "usr" / "lib" / "nightmare" / "python" / "nightmare_identity"
    assert sorted(p.name for p in base.iterdir()) == ["__init__.py", "mod.py"]
    assert res.layer_files["python-packages"] == 2


def test_cli_assemble_and_validate(fake_repo, tmp_path, nm):
    out = tmp_path / "cli-out"
    # The CLI always uses the real repo root, so only check argument handling here.
    proc = nm("validate-profile", str(out))
    assert proc.returncode == 1 and "missing" in proc.stderr
