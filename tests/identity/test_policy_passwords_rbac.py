from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from nightmare_identity import passwords, policy, rbac

REPO = Path(__file__).resolve().parents[2]
POLICY = policy.DEFAULT_POLICY


def test_shipped_policy_file_equals_defaults():
    shipped = policy.load_policy(REPO / "auth" / "airootfs" / "etc" / "nightmare" / "policy.json")
    assert shipped == policy.DEFAULT_POLICY


def test_pwquality_conf_matches_policy():
    text = (REPO / "auth" / "airootfs" / "etc" / "security" / "pwquality.conf.d" / "10-nightmare.conf").read_text()
    conf = dict(re.findall(r"^(\w+)\s*=\s*(.+)$", text, re.M))
    pw = POLICY.password
    assert int(conf["minlen"]) == pw.min_length
    assert int(conf["minclass"]) == pw.min_classes
    assert int(conf["maxrepeat"]) == pw.max_repeat
    assert int(conf["difok"]) == pw.difok
    assert tuple(conf["badwords"].split()) == pw.badwords
    assert conf["enforcing"] == "1"


def test_missing_policy_file_means_defaults(tmp_path):
    assert policy.load_policy(tmp_path / "none.json") == policy.DEFAULT_POLICY


def test_policy_can_tighten(tmp_path):
    data = POLICY.to_dict()
    data["password"]["min_length"] = 16
    data["lockout"]["deny"] = 2
    data["mfa"]["required_for"] = [*data["mfa"]["required_for"], "audit.read"]
    data["password"]["badwords"].append("Hunter")
    p = policy.policy_from_dict(data)
    assert p.password.min_length == 16 and p.lockout.deny == 2 and "audit.read" in p.mfa.required_for
    assert "hunter" in p.password.badwords and "legion" in p.password.badwords


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("password", "min_length"), 8),
        (("password", "min_classes"), 2),
        (("password", "max_repeat"), 10),
        (("lockout", "deny"), 10),
        (("lockout", "unlock_seconds"), 1),
        (("mfa", "recent_seconds"), 99999),
        (("sessions", "elevated_ttl_seconds"), 86400),
    ],
)
def test_policy_cannot_be_weakened(path, value):
    data = POLICY.to_dict()
    data[path[0]][path[1]] = value
    with pytest.raises(policy.PolicyError):
        policy.policy_from_dict(data)


def test_baseline_mfa_operations_cannot_be_dropped():
    data = POLICY.to_dict()
    data["mfa"]["required_for"].remove("mfa.reset")
    with pytest.raises(policy.PolicyError, match="baseline"):
        policy.policy_from_dict(data)


@pytest.mark.parametrize("mutate", [lambda d: d.update(extra=1), lambda d: d["password"].update(bogus=1), lambda d: d.update(schema=2), lambda d: d["lockout"].update(deny="3"), lambda d: d["lockout"].update(deny=True)])
def test_policy_rejects_unknown_or_mistyped(mutate):
    data = POLICY.to_dict()
    mutate(data)
    with pytest.raises(policy.PolicyError):
        policy.policy_from_dict(data)


def test_invalid_json_policy_is_an_error_not_defaults(tmp_path):
    bad = tmp_path / "p.json"
    bad.write_text("{nope")
    with pytest.raises(policy.PolicyError):
        policy.load_policy(bad)


PW = POLICY.password


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        ("Legion", {"too-short", "too-few-classes", "public-password"}),
        ("legion", {"too-short", "too-few-classes", "public-password"}),
        ("aB3$aB3$aB3$", set()),
        ("correct-Horse-battery-9", set()),
        ("aaaa1111BBBB", {"too-many-repeats", "too-few-classes"} - {"too-few-classes"}),
        ("Nightmare-2026-xyz", {"contains-badword"}),
        ("short1A!", {"too-short"}),
        ("alllowercaseletters", {"too-few-classes"}),
        ("with\ttab-Ab3-xyzxyz", {"control-chars"}),
    ],
)
def test_check_password(password, expected):
    assert set(passwords.check_password(password, PW)) >= expected
    if not expected:
        assert passwords.check_password(password, PW) == []


def test_password_vs_username_and_old():
    assert "contains-username" in passwords.check_password("Maria-2026-pass!!", PW, username="maria")
    assert "contains-username" not in passwords.check_password("Zq9-2026-pass!!", PW, username="ab")
    assert "too-similar-to-old" in passwords.check_password("abcdEFGH-1234!", PW, old="abcdEFGH-1234?")
    assert "too-similar-to-old" not in passwords.check_password("Zx9#Qw7$Lm2!", PW, old="abcdEFGH-1234?")


def test_rbac_precedence_and_permissions():
    assert rbac.role_for_groups({"users", "nm-analyst", "nm-admin"}).name == "admin"
    assert rbac.role_for_groups({"nm-pending"}).name == "pending"
    assert rbac.role_for_groups({"users"}) is None
    owner, admin, pending = rbac.BY_NAME["owner"], rbac.BY_NAME["admin"], rbac.BY_NAME["pending"]
    assert all(rbac.allowed(owner, p) for p in rbac.PERMISSIONS)
    assert not rbac.allowed(admin, "identity.manage") and not rbac.allowed(admin, "mfa.reset")
    assert not rbac.allowed(pending, "audit.read") and not rbac.allowed(None, "system.status")
    with pytest.raises(ValueError):
        rbac.allowed(owner, "nope")


def test_every_sensitive_operation_belongs_only_to_the_owner():
    for perm in policy.SENSITIVE_BASELINE:
        holders = {r.name for r in rbac.ROLES if perm in r.permissions}
        assert holders == {"owner"}, perm


def test_role_gids_match_sysusers_file():
    text = (REPO / "auth" / "airootfs" / "usr" / "lib" / "sysusers.d" / "nightmare.conf").read_text()
    declared = {name: int(gid) for name, gid in re.findall(r"^g\s+(\S+)\s+(\d+)", text, re.M)}
    assert declared == {r.group: r.gid for r in rbac.ROLES}


def test_committed_sudoers_is_generated_output():
    committed = (REPO / "auth" / "airootfs" / "etc" / "sudoers.d" / "10-nightmare").read_text()
    assert committed == rbac.render_sudoers()
    assert "%nm-owner" in committed and "%nm-admin" in committed
    assert "operator" not in committed.split("Defaults")[-1] and "NOPASSWD" not in committed
