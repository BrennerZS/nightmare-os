from __future__ import annotations

import re
import shutil
import subprocess

import pytest

from nightmare_build import credentials as c

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl required")


def test_sha512_crypt_reference_vector():
    # Test vector from Ulrich Drepper's SHA-crypt specification (the reference for $6$ hashes).
    assert c.hash_password("Hello world!", "saltstring") == (
        "$6$saltstring$svn8UoSVapNtMuq1ukKS4tPQd8iKwSMHWjl/O817G3uBnIFNjnQJuesI68u4OTLiBFdcbYEdFCoEOfaS35inz1"
    )


def test_password_never_in_argv(monkeypatch):
    seen = {}
    real = subprocess.run

    def spy(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["input"] = kwargs.get("input")
        return real(cmd, **kwargs)

    monkeypatch.setattr(subprocess, "run", spy)
    c.hash_password("Legion", "abcdefgh")
    assert "Legion" not in " ".join(seen["cmd"])
    assert seen["input"] == "Legion\n"


def test_salt_validation_and_determinism():
    with pytest.raises(c.CredentialError):
        c.hash_password("x", "bad salt!")
    with pytest.raises(c.CredentialError):
        c.hash_password("x", "a" * 17)
    with pytest.raises(c.CredentialError):
        c.hash_password("a\nb", "abc")
    assert c.make_salt("seed") == c.make_salt("seed")
    assert c.make_salt("seed") != c.make_salt("other")
    assert re.fullmatch(r"[A-Za-z0-9./]{16}", c.make_salt())
    assert c.make_salt() != c.make_salt()


def test_dev_plan_is_the_public_pair_and_reproducible():
    plan = c.plan_credentials("dev")
    assert (plan.mode, plan.user, plan.password) == ("static-dev", "Secret", "Legion")
    assert plan.password_hash == c.plan_credentials("dev").password_hash
    assert plan.password_hash.startswith("$6$")


def test_production_wizard_has_no_credentials():
    plan = c.plan_credentials("production", "wizard")
    assert plan.mode == "none" and not plan.has_account
    assert plan.user is None and plan.password is None and plan.password_hash is None


def test_production_individual_generates_unique_strong_passwords():
    a = c.plan_credentials("production", "individual")
    b = c.plan_credentials("production", "individual")
    assert a.mode == "individual" and a.user == "owner"
    assert a.password != b.password and a.password_hash != b.password_hash
    assert a.password != "Legion"
    assert len(a.password) >= 20


def test_generated_passwords_have_all_character_classes_and_no_lookalikes():
    for _ in range(50):
        pw = c.generate_temp_password(24)
        assert re.search(r"[a-z]", pw) and re.search(r"[A-Z]", pw) and re.search(r"\d", pw) and re.search(r"[-_=+]", pw)
        assert not set(pw) & set("0O1lI")
    with pytest.raises(c.CredentialError):
        c.generate_temp_password(8)


def test_unknown_edition_or_mode():
    with pytest.raises(c.CredentialError):
        c.plan_credentials("server")
    with pytest.raises(c.CredentialError):
        c.plan_credentials("production", "magic")
