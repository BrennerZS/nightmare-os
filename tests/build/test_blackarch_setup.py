"""setup-blackarch-host.sh with fake curl/gpg/bsdtar/pacman: only a pinned signer may be accepted."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "setup-blackarch-host.sh"
PINNED = "8F9A9793CB8591147C2EC70566E0CDBD1E01F333"
pytestmark = pytest.mark.skipif(os.geteuid() != 0, reason="the script insists on root")


def fake(path: Path, body: str) -> str:
    path.write_text("#!/usr/bin/env bash\n" + body)
    path.chmod(0o755)
    return str(path)


def run_setup(tmp_path: Path, valid_sig_fpr: str | None, pkg: str = "blackarch-keyring-20251201-1-any.pkg.tar.zst"):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    conf = tmp_path / "pacman.conf"
    conf.write_text("[core]\nInclude = /etc/pacman.d/mirrorlist\n")
    mirror = tmp_path / "mirror"
    mirror.mkdir()
    fake(bin_ / "curl", 'out=""\nwhile (( $# )); do case "$1" in -o) out="$2"; shift;; -O) ;; -*) ;; *) url="$1";; esac; shift; done\n'
         'f="${out:-$(basename "$url")}"; echo data > "$f"\n')
    fake(bin_ / "bsdtar", f'echo "%FILENAME%"; echo "{pkg}"\n')
    sig = f'echo "[GNUPG:] VALIDSIG AAAA 2026-01-01 1 0 4 0 1 10 00 {valid_sig_fpr}"' if valid_sig_fpr else 'echo "[GNUPG:] BADSIG"'
    fake(bin_ / "gpg", f'if [[ "$*" == *--verify* ]]; then {sig}; fi\nif [[ "$*" == *--export* ]]; then echo fake-key; fi\nexit 0\n')
    fake(bin_ / "pacman", f'echo "$*" >> "{tmp_path}/pacman.log"\n')
    fake(bin_ / "pacman-key", f'echo "$*" >> "{tmp_path}/pacman.log"\n')
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "PACMAN_CONF": str(conf), "MIRRORLIST_DIR": str(mirror)}
    r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, env=env)
    return r, conf, tmp_path / "pacman.log"


def test_pinned_signer_is_accepted_and_pacman_conf_gets_the_repo_once(tmp_path: Path):
    r, conf, log = run_setup(tmp_path, PINNED)
    assert r.returncode == 0, r.stderr
    assert conf.read_text().count("[blackarch]") == 1
    text = log.read_text()
    assert "--lsign-key" in text and "-U --noconfirm blackarch-keyring" in text and "--populate blackarch" in text
    assert text.index("--lsign-key") < text.index("-U --noconfirm")


def test_signer_that_is_not_pinned_is_refused_before_anything_is_installed(tmp_path: Path):
    r, conf, log = run_setup(tmp_path, "0" * 40)
    assert r.returncode != 0 and "NOT in" in r.stderr
    assert not log.exists() and "[blackarch]" not in conf.read_text()


def test_invalid_signature_is_refused(tmp_path: Path):
    r, conf, log = run_setup(tmp_path, None)
    assert r.returncode != 0 and "invalid" in r.stderr and not log.exists()


def test_odd_keyring_file_names_are_refused(tmp_path: Path):
    r, _, log = run_setup(tmp_path, PINNED, pkg="../../evil.pkg.tar.zst")
    assert r.returncode != 0 and "unexpected keyring file name" in r.stderr and not log.exists()


def test_dry_run_touches_nothing():
    r = subprocess.run(["bash", str(SCRIPT), "--dry-run"], capture_output=True, text=True)
    assert r.returncode == 0 and "pinned signers" in r.stdout
