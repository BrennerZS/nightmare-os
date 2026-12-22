"""Shell scripts exercised with fakes: package check, build pipeline, size gate, ISO verification."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def run(cmd: list[str], env: dict | None = None, **kw) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **(env or {})}, **kw)


def fake(path: Path, body: str) -> Path:
    path.write_text("#!/usr/bin/env bash\n" + body)
    path.chmod(0o755)
    return path


def test_verify_packages_reports_every_missing_package(tmp_path: Path):
    pm = fake(tmp_path / "pacman", 'case "$2" in --) n="$3";; *) n="$2";; esac\n[[ $n == ghost* ]] && exit 1\nexit 0\n')
    lst = tmp_path / "list"
    lst.write_text("# comment\nbash\nghost-one   # inline\n\nnmap\nghost-two\n")
    r = run([str(SCRIPTS / "verify-packages.sh"), str(lst)], {"PACMAN": str(pm)})
    assert r.returncode == 1 and "ghost-one" in r.stderr and "ghost-two" in r.stderr and "2 of 4" in r.stderr
    lst.write_text("bash\nnmap\n")
    r = run([str(SCRIPTS / "verify-packages.sh"), str(lst)], {"PACMAN": str(pm)})
    assert r.returncode == 0 and "all 2 packages found" in r.stdout


def make_build_env(tmp_path: Path, iso_bytes: int) -> dict:
    fake(tmp_path / "mkarchiso", f'out=""\nwhile getopts "vw:o:" o; do case $o in o) out="$OPTARG";; w) work="$OPTARG";; esac; done\nOPTIND=1\ntruncate -s {iso_bytes} "$out/nightmare-os-test.iso"\nwhile getopts "vw:o:" o; do :; done\nmkdir -p "$work/x86_64/airootfs/var/lib/pacman/local"\n')
    fake(tmp_path / "pacman", "exit 0\n")
    return {"MKARCHISO": str(tmp_path / "mkarchiso"), "PACMAN": str(tmp_path / "pacman"), "NM_WORKDIR": str(tmp_path / "w"), "NM_OUTDIR": str(tmp_path / "o")}


@pytest.mark.skipif(os.geteuid() != 0, reason="build.sh requires root like mkarchiso")
def test_build_pipeline_passes_below_the_limit_and_writes_checksum(tmp_path: Path):
    env = make_build_env(tmp_path, 1_000_000)
    r = run(["bash", str(SCRIPTS / "build.sh")], env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "o" / "nightmare-os-test.iso.sha256").is_file()
    assert list((tmp_path / "o").glob("*.md")) and list((tmp_path / "o").glob("*.json")), "package/size report missing"
    assert (tmp_path / "w" / "profile" / "profiledef.sh").is_file()


@pytest.mark.skipif(os.geteuid() != 0, reason="build.sh requires root like mkarchiso")
def test_build_fails_when_the_iso_is_one_byte_over_the_limit(tmp_path: Path):
    env = make_build_env(tmp_path, 5_000_000_001)
    r = run(["bash", str(SCRIPTS / "build.sh")], env)
    assert r.returncode != 0 and "size gate failed" in r.stderr
    assert not list((tmp_path / "o").glob("*.sha256")), "no checksum is published for a rejected ISO"


@pytest.mark.skipif(os.geteuid() != 0, reason="build.sh requires root like mkarchiso")
def test_build_accepts_exactly_the_limit(tmp_path: Path):
    env = make_build_env(tmp_path, 5_000_000_000)
    assert run(["bash", str(SCRIPTS / "build.sh")], env).returncode == 0


@pytest.mark.skipif(os.geteuid() != 0, reason="build.sh requires root like mkarchiso")
def test_build_stops_when_a_package_is_missing(tmp_path: Path):
    env = make_build_env(tmp_path, 1000)
    fake(tmp_path / "pacman", "exit 1\n")
    r = run(["bash", str(SCRIPTS / "build.sh")], env)
    assert r.returncode != 0 and "missing from the configured repositories" in r.stderr
    assert not list((tmp_path / "o").glob("*.iso"))


def test_build_without_mkarchiso_says_so(tmp_path: Path):
    r = run(["bash", str(SCRIPTS / "build.sh")], {"MKARCHISO": "definitely-not-installed"})
    assert r.returncode != 0 and "mkarchiso not found" in r.stderr


def test_independence_check_passes_on_the_real_repo():
    assert run(["bash", str(SCRIPTS / "check-independence.sh")]).returncode == 0


def test_independence_check_catches_a_reference(tmp_path: Path):
    repo = tmp_path / "r"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPTS / "check-independence.sh", repo / "scripts")
    (repo / "x.sh").write_text("source ../dreaming-os/lib.sh\n")
    assert run(["bash", str(repo / "scripts/check-independence.sh")]).returncode == 1


@pytest.mark.skipif(not (shutil.which("grub-mkrescue") and shutil.which("xorriso")), reason="needs grub-mkrescue")
def test_verify_iso_accepts_a_complete_synthetic_iso_and_rejects_an_incomplete_one(repo: Path, tmp_path: Path):
    def make(files: list[str], name: str) -> Path:
        stage = tmp_path / name
        for f in files:
            p = stage / f.lstrip("/")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x")
        (stage / "boot/grub").mkdir(parents=True, exist_ok=True)
        (stage / "boot/grub/grub.cfg").write_text("set timeout=0\n")
        iso = tmp_path / f"{name}.iso"
        subprocess.run(["grub-mkrescue", "-o", str(iso), str(stage)], check=True, capture_output=True)
        return iso

    full = ["nightmare/boot/x86_64/vmlinuz-linux", "nightmare/boot/x86_64/initramfs-linux.img", "nightmare/x86_64/airootfs.sfs", "boot/grub/loopback.cfg", "boot/grub/themes/nightmare/theme.txt", "syslinux/syslinux.cfg"]
    good = run(["bash", str(SCRIPTS / "verify-iso.sh"), str(make(full, "good"))])
    assert good.returncode == 0, good.stdout
    bad = run(["bash", str(SCRIPTS / "verify-iso.sh"), str(make(full[:2], "bad"))])
    assert bad.returncode == 1 and "FAIL  root filesystem squashfs" in bad.stdout


def test_lint_script_passes(repo: Path):
    r = run(["bash", str(SCRIPTS / "lint.sh")])
    assert r.returncode == 0, r.stdout + r.stderr
