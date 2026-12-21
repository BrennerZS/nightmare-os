"""pam-apply against fixtures that imitate the stock Arch pambase layout.

The fixtures are written from knowledge of the Arch package, NOT copied from a 2026 pambase
(the sandbox cannot download it). The script must also fail loudly when the layout differs, so
that an upstream change breaks the image build instead of silently weakening it.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parents[2] / "auth" / "airootfs" / "usr" / "lib" / "nightmare"

SYSTEM_AUTH = """#%PAM-1.0
auth       required                    pam_faillock.so      preauth
-auth      [success=2 default=ignore]  pam_systemd_home.so
auth       [success=1 default=bad]     pam_unix.so          try_first_pass nullok
auth       [default=die]               pam_faillock.so      authfail
auth       optional                    pam_permit.so
auth       required                    pam_env.so
auth       required                    pam_faillock.so      authsucc

account    required                    pam_unix.so
account    optional                    pam_permit.so
account    required                    pam_time.so

password   [success=1 default=ignore]  pam_unix.so          try_first_pass nullok shadow
password   required                    pam_deny.so
password   optional                    pam_permit.so

session    required                    pam_limits.so
session    required                    pam_unix.so
session    optional                    pam_permit.so
"""
SYSTEM_LOGIN = """#%PAM-1.0
auth       required   pam_shells.so
auth       requisite  pam_nologin.so
auth       include    system-auth

account    required   pam_access.so
account    include    system-auth

password   include    system-auth

session    optional   pam_loginuid.so
session    include    system-auth
session    optional   pam_motd.so
"""
SUDO = "#%PAM-1.0\nauth\t\tinclude\t\tsystem-auth\naccount\t\tinclude\t\tsystem-auth\nsession\t\tinclude\t\tsystem-auth\n"


@pytest.fixture
def pamdir(tmp_path: Path) -> Path:
    d = tmp_path / "pam.d"
    d.mkdir()
    for name, text in (("system-auth", SYSTEM_AUTH), ("system-login", SYSTEM_LOGIN), ("sudo", SUDO), ("sudo-i", SUDO)):
        (d / name).write_text(text)
    return d


def apply(pamdir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(SCRIPT_DIR / "pam-apply")], capture_output=True, text=True, env={**os.environ, "NM_PAM_DIR": str(pamdir)}, check=False)


def lines(path: Path) -> list[str]:
    return [ln for ln in path.read_text().splitlines() if ln and not ln.startswith("#")]


def index(rows: list[str], needle: str) -> int:
    return next(i for i, r in enumerate(rows) if needle in r)


def test_applies_policy_in_the_right_places(pamdir: Path):
    proc = apply(pamdir)
    assert proc.returncode == 0, proc.stderr
    auth = lines(pamdir / "system-auth")
    assert not any("pam_unix.so" in r and "nullok" in r for r in auth)  # empty passwords refused
    pw = [r for r in auth if r.startswith("password")]
    assert "pam_pwquality" in pw[0] and "pam_unix.so" in pw[1]  # quality check before the password is stored
    login = lines(pamdir / "system-login")
    assert index(login, "system-auth") < index(login, "pam_google_authenticator") < index(login, "pam_u2f")
    assert any(r.startswith("auth") and "pam_google_authenticator" in r for r in login)
    hook = [r for r in login if "pam-session-hook" in r]
    assert len(hook) == 1 and hook[0].startswith("session") and "optional" in hook[0]
    assert login.index(hook[0]) > index([r for r in login if r.startswith("session")], "system-auth") + 0
    for name in ("sudo", "sudo-i"):
        rows = lines(pamdir / name)
        assert index(rows, "system-auth") < index(rows, "pam_google_authenticator") < index(rows, "pam_u2f")
        assert not any("pam-session-hook" in r for r in rows)


def test_second_factor_lines_only_skip_users_without_enrolment(pamdir: Path):
    apply(pamdir)
    text = (pamdir / "system-login").read_text()
    ga = next(ln for ln in text.splitlines() if "pam_google_authenticator" in ln)
    u2f = next(ln for ln in text.splitlines() if "pam_u2f" in ln)
    assert ga.split()[1] == "required" and "nullok" in ga and "user=root" in ga
    assert "${USER}.totp" in ga  # literal for PAM, not expanded by the shell
    assert u2f.split()[1] == "required" and "nouserok" in u2f


def test_is_idempotent(pamdir: Path):
    assert apply(pamdir).returncode == 0
    first = {p.name: p.read_text() for p in pamdir.iterdir()}
    assert apply(pamdir).returncode == 0
    assert {p.name: p.read_text() for p in pamdir.iterdir()} == first
    assert (pamdir / "system-login").read_text().count("pam_google_authenticator") == 1


def drop_lines(path: Path, pattern: str) -> None:
    kept = [ln for ln in path.read_text().splitlines() if not re.search(pattern, ln)]
    assert len(kept) < len(path.read_text().splitlines()), "the mutation must change the file"
    path.write_text("\n".join(kept) + "\n")


@pytest.mark.parametrize(
    "victim,pattern,message",
    [
        ("system-auth", r"^password.*pam_unix\.so", "no password pam_unix line"),
        ("system-login", r"^auth\s+include", "anchor not found"),
        ("system-login", r"^session\s+include", "anchor not found"),
        ("sudo", r"^auth\s+include", "anchor not found"),
    ],
)
def test_fails_loudly_when_an_anchor_line_is_missing(pamdir: Path, victim: str, pattern: str, message: str):
    drop_lines(pamdir / victim, pattern)
    proc = apply(pamdir)
    assert proc.returncode != 0 and "ERROR" in proc.stderr and message in proc.stderr


def test_fails_when_a_pam_file_is_missing(pamdir: Path):
    (pamdir / "system-login").unlink()
    proc = apply(pamdir)
    assert proc.returncode != 0 and "missing PAM file" in proc.stderr


def test_sudo_i_is_optional_but_sudo_is_not(pamdir: Path):
    (pamdir / "sudo-i").unlink()
    assert apply(pamdir).returncode == 0
    (pamdir / "sudo").unlink()
    assert apply(pamdir).returncode != 0
