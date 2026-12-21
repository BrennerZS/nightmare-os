"""Our TOTP file format against the real pam_google_authenticator (through pamtester).

Skipped when the PAM module, pamtester, pexpect or root rights are missing.
"""

from __future__ import annotations

import glob
import os
import shutil
import time
from pathlib import Path

import pytest

from nightmare_identity import totp
from nightmare_identity.totp import GoogleAuthFile

pexpect = pytest.importorskip("pexpect")
MODULE = next(iter(glob.glob("/lib/*/security/pam_google_authenticator.so") + glob.glob("/usr/lib/security/pam_google_authenticator.so")), None)
pytestmark = pytest.mark.skipif(
    not (MODULE and shutil.which("pamtester") and os.geteuid() == 0 and Path("/etc/pam.d").is_dir()),
    reason="needs pam_google_authenticator, pamtester and root",
)

SERVICE = "nm-test-totp"


@pytest.fixture
def service(tmp_path: Path):
    secret_dir = tmp_path / "mfa"
    secret_dir.mkdir()
    pam = Path("/etc/pam.d") / SERVICE
    # Same options as auth/airootfs/usr/lib/nightmare/pam-apply, with a test directory.
    pam.write_text(f"auth required pam_google_authenticator.so secret={secret_dir}/${{USER}}.totp user=root\naccount required pam_permit.so\n")
    yield secret_dir
    pam.unlink(missing_ok=True)


def install(secret_dir: Path, ga: GoogleAuthFile, user: str = "nobody") -> None:
    f = secret_dir / f"{user}.totp"
    f.write_text(ga.render())
    f.chmod(0o400)


def attempt(code: str, user: str = "nobody") -> bool:
    child = pexpect.spawn("pamtester", [SERVICE, user, "authenticate"], timeout=15, encoding="utf-8")
    child.expect(r"[Vv]erification code")
    child.sendline(code)
    child.expect(pexpect.EOF)
    child.close()
    return child.exitstatus == 0


def test_pam_module_accepts_the_current_code_and_rejects_replay_and_garbage(service: Path):
    ga = GoogleAuthFile.create()
    install(service, ga)
    now = time.time()
    good = totp.totp(ga.secret, now)
    assert attempt("000000") is False
    assert attempt(good) is True
    assert attempt(good) is False  # DISALLOW_REUSE written back by the real module


def test_pam_module_accepts_our_scratch_codes_once(service: Path):
    ga = GoogleAuthFile.create()
    install(service, ga)
    scratch = ga.scratch_codes[0]
    assert attempt(scratch) is True
    assert attempt(scratch) is False


def test_pam_module_rejects_a_world_readable_secret_file(service: Path):
    ga = GoogleAuthFile.create()
    install(service, ga)
    (service / "nobody.totp").chmod(0o644)
    assert attempt(totp.totp(ga.secret, time.time())) is False
