from __future__ import annotations

import json

import pytest

from nightmare_identity import rbac
from nightmare_identity.audit import AuditLog
from nightmare_identity.directory import Directory, DirectoryError, mask_cpf, validate_cpf

VALID = "529.982.247-25"  # public example with correct check digits
OWNER, ADMIN, AUDITOR, USER = (rbac.BY_NAME[n] for n in ("owner", "admin", "auditor", "user"))


@pytest.fixture
def d(tmp_path):
    t = [1_700_000_000.0]
    dr = Directory(tmp_path / "dir.json", AuditLog(tmp_path / "audit.log"), clock=lambda: t[0])
    dr.t = t
    return dr


def test_cpf_validation_is_format_and_check_digits_only():
    assert validate_cpf(VALID) == "52998224725"
    for bad in ("111.111.111-11", "529.982.247-24", "123", "abc", ""):
        with pytest.raises(DirectoryError):
            validate_cpf(bad)
    assert mask_cpf("52998224725") == "***.***.***-25"


def test_cpf_needs_legal_basis_and_purpose(d):
    with pytest.raises(DirectoryError):
        d.add("owner", OWNER, "a@x.com", cpf=VALID)
    with pytest.raises(DirectoryError):
        d.add("owner", OWNER, "a@x.com", cpf=VALID, legal_basis="because", purpose="kyc")
    uid = d.add("owner", OWNER, "a@x.com", cpf=VALID, legal_basis="contract", purpose="account administration")
    with pytest.raises(DirectoryError):
        d.add("owner", OWNER, "A@x.com")  # duplicate email, case-insensitive
    assert d.find("owner", OWNER, "id", uid)["cpf"] == "***.***.***-25"


def test_only_reveal_holders_can_search_or_reveal_cpf(d):
    uid = d.add("owner", OWNER, "a@x.com", cpf=VALID, legal_basis="consent", purpose="p")
    assert d.find("adm", ADMIN, "email", "A@x.com")["id"] == uid  # email search needs identity.list
    with pytest.raises(DirectoryError):
        d.find("adm", ADMIN, "cpf", VALID, purpose="p")
    with pytest.raises(DirectoryError):
        d.reveal_cpf("adm", ADMIN, uid, "p")
    with pytest.raises(DirectoryError):
        d.find("owner", OWNER, "cpf", VALID)  # no purpose
    assert d.find("owner", OWNER, "cpf", VALID, purpose="support ticket 7")["id"] == uid
    assert d.reveal_cpf("owner", OWNER, uid, "legal request 12") == "52998224725"
    with pytest.raises(DirectoryError):
        d.find("x", USER, "email", "a@x.com")
    with pytest.raises(DirectoryError):
        d.find("owner", OWNER, "name", "Ana")  # no free-text people search


def test_cpf_never_reaches_audit_log_or_export(d, tmp_path):
    uid = d.add("owner", OWNER, "a@x.com", cpf=VALID, legal_basis="consent", purpose="p")
    d.find("owner", OWNER, "cpf", VALID, purpose="x"); d.reveal_cpf("owner", OWNER, uid, "y")
    rows = d.export("aud", rbac.BY_NAME["owner"])
    blob = json.dumps(rows) + (tmp_path / "audit.log").read_text()
    assert "52998224725" not in blob and "529.982.247-25" not in blob
    assert rows[0]["cpf"] == "***.***.***-25"
    with pytest.raises(DirectoryError):
        d.export("aud", ADMIN)  # admin lacks audit.export
    assert oct((tmp_path / "dir.json").stat().st_mode & 0o777) == "0o600"


def test_every_sensitive_access_is_audited_including_denials(d, tmp_path):
    uid = d.add("owner", OWNER, "a@x.com", cpf=VALID, legal_basis="consent", purpose="p")
    with pytest.raises(DirectoryError):
        d.reveal_cpf("adm", ADMIN, uid, "p")
    d.reveal_cpf("owner", OWNER, uid, "p")
    actions = [(r["action"], r["outcome"]) for r in AuditLog(tmp_path / "audit.log").read()]
    assert ("directory.reveal", "denied") in actions and ("directory.reveal", "ok") in actions
    assert AuditLog(tmp_path / "audit.log").verify().ok


def test_suspend_recover_and_retention(d):
    uid = d.add("owner", OWNER, "a@x.com")
    with pytest.raises(DirectoryError):
        d.set_suspended("aud", AUDITOR, uid, True, "r")
    d.set_suspended("owner", OWNER, uid, True, "abuse report 3")
    assert d.find("owner", OWNER, "id", uid)["suspended"] is True
    d.set_suspended("owner", OWNER, uid, False, "verified")
    d.t[0] += 400 * 86400
    assert d.apply_retention("owner", OWNER, 365) == 3  # created, suspended, recovered are all older
    assert d._load()[uid]["history"] == []
