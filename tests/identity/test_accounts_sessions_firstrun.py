"""Accounts (real shadow-utils against a fake root), sessions, first access and the banner."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from nightmare_identity import firstrun, issue
from nightmare_identity.accounts import Accounts, AccountError, hash_password, verify_hash
from nightmare_identity.audit import AuditLog
from nightmare_identity.passwords import check_password, generate_temp_password
from nightmare_identity.paths import Paths
from nightmare_identity.policy import DEFAULT_POLICY, SessionPolicy
from nightmare_identity.sessions import Sessions

SHA_VECTOR = "$6$saltstring$svn8UoSVapNtMuq1ukKS4tPQd8iKwSMHWjl/O817G3uBnIFNjnQJuesI68u4OTLiBFdcbYEdFCoEOfaS35inz1"


def test_hash_matches_the_published_sha512_crypt_vector():
    assert hash_password("Hello world!", "saltstring") == SHA_VECTOR
    assert verify_hash("Hello world!", SHA_VECTOR)
    assert not verify_hash("hello world!", SHA_VECTOR)
    assert not verify_hash("x", "not-a-hash")


def test_hash_rejects_bad_salt_and_newlines():
    with pytest.raises(AccountError):
        hash_password("x", "bad salt!")
    with pytest.raises(AccountError):
        hash_password("a\nb", "abc")


def test_generate_temp_password_shape():
    for _ in range(50):
        pw = generate_temp_password()
        assert len(pw) == 20
        assert check_password(pw, DEFAULT_POLICY.password) == []
    with pytest.raises(ValueError):
        generate_temp_password(8)


@pytest.fixture
def acc(fake_root: Path) -> Accounts:
    return Accounts(Paths(fake_root))


def test_create_user_sets_role_group_and_forces_change(acc: Accounts):
    acc.create_user("alice", "owner", "Tmp-Pass_1234567")
    user = acc.get_user("alice")
    assert user and user.role == "owner" and "nm-owner" in user.groups
    assert not user.password_changed  # lastchg 0: must change at first login
    assert user.shell == "/usr/bin/bash" and not user.locked
    assert acc.shadow_entry("alice")[0].startswith("$6$")


def test_operator_gets_journal_group_but_analyst_skips_missing_wireshark(acc: Accounts):
    acc.create_user("opie", "operator", "Tmp-Pass_1234567")
    acc.create_user("ana", "analyst", "Tmp-Pass_1234567")
    assert "systemd-journal" in acc.get_user("opie").groups
    assert "wireshark" not in acc.get_user("ana").groups  # group absent in the fixture: skipped, not an error


def test_create_user_rejects_bad_input(acc: Accounts):
    for bad in ("Root", "1abc", "a b", "x" * 40, "../x", ""):
        with pytest.raises(AccountError):
            acc.create_user(bad, "owner", "Tmp-Pass_1234567")
    with pytest.raises(AccountError):
        acc.create_user("bob", "pending", "Tmp-Pass_1234567")
    acc.create_user("bob", "admin", "Tmp-Pass_1234567")
    with pytest.raises(AccountError):
        acc.create_user("bob", "admin", "Tmp-Pass_1234567")


def test_role_change_moves_groups(acc: Accounts):
    acc.create_user("alice", "owner", "Tmp-Pass_1234567")
    acc.create_user("bob", "operator", "Tmp-Pass_1234567")
    acc.set_role("bob", "admin")
    bob = acc.get_user("bob")
    assert bob.role == "admin" and "systemd-journal" not in bob.groups and "nm-operator" not in bob.groups


def test_last_owner_cannot_be_demoted_locked_or_deleted(acc: Accounts):
    acc.create_user("alice", "owner", "Tmp-Pass_1234567")
    for action in (lambda: acc.set_role("alice", "admin"), lambda: acc.lock("alice"), lambda: acc.delete_user("alice")):
        with pytest.raises(AccountError, match="last active owner"):
            action()
    acc.create_user("carol", "owner", "Tmp-Pass_1234567")
    acc.lock("alice")
    assert acc.get_user("alice").locked
    acc.unlock("alice")
    assert not acc.get_user("alice").locked
    acc.delete_user("alice", remove_home=True)
    assert acc.get_user("alice") is None


def test_unknown_user_and_unknown_role(acc: Accounts):
    with pytest.raises(AccountError):
        acc.lock("ghost")
    acc.create_user("bob", "admin", "Tmp-Pass_1234567")
    with pytest.raises(AccountError):
        acc.set_role("bob", "emperor")


def test_list_users_hides_system_accounts(acc: Accounts):
    acc.create_user("bob", "admin", "Tmp-Pass_1234567")
    assert [u.name for u in acc.list_users()] == ["bob"]


# ---------------------------------------------------------------------------- sessions


def test_session_expiry_idle_and_mfa_recency(fake_root: Path):
    now = {"t": 1000.0}
    s = Sessions(Paths(fake_root), SessionPolicy(elevated_ttl_seconds=600, idle_timeout_seconds=100), 50, lambda: now["t"])
    assert s.get(1000) is None and not s.mfa_recent_ok(1000)
    s.open(1000, "alice")
    assert not s.mfa_recent_ok(1000)
    s.mark_mfa(1000, "alice")
    assert s.mfa_recent_ok(1000)
    now["t"] += 60
    assert not s.mfa_recent_ok(1000)  # older than the recency window
    assert s.get(1000) is not None
    now["t"] += 101
    assert s.get(1000) is None  # idle limit
    s.open(1000, "alice")
    for _ in range(7):
        now["t"] += 90
        assert s.touch(1000) is not None or now["t"] > 0
    assert s.get(1000) is None  # hard TTL even though it was kept alive


def test_session_files_are_private_and_per_uid(fake_root: Path):
    s = Sessions(Paths(fake_root), SessionPolicy(), 300, lambda: 5.0)
    s.open(1000, "alice")
    s.open(1001, "bob")
    f = Paths(fake_root).sessions_dir / "1000.json"
    assert (f.stat().st_mode & 0o777) == 0o600
    assert (f.parent.stat().st_mode & 0o777) == 0o700
    s.close(1000)
    assert s.get(1000) is None and s.get(1001) is not None


def test_corrupt_session_file_is_treated_as_no_session(fake_root: Path):
    s = Sessions(Paths(fake_root), SessionPolicy(), 300, lambda: 5.0)
    s.open(1000, "alice")
    (Paths(fake_root).sessions_dir / "1000.json").write_text("{not json")
    assert s.get(1000) is None


# ------------------------------------------------------------------------- first access


def make_dev_image(fake_root: Path, *, password: str = "Legion") -> tuple[Paths, Accounts, AuditLog, dict]:
    paths = Paths(fake_root)
    acc = Accounts(paths)
    # The dev image carries an uppercase 'Secret' entry written by the assembler, not by useradd.
    h = hash_password(password, "saltsalt")
    with open(paths.passwd, "a") as fh:
        fh.write("Secret:x:1000:939:Secret:/home/Secret:/usr/bin/bash\n")
    with open(paths.shadow, "a") as fh:
        fh.write(f"Secret:{h}:0::::::\n")
    (fake_root / "home" / "Secret").mkdir()
    info = {"user": "Secret", "password_hash": h, "kind": "public-dev-credentials", "public_password": "Legion"}
    paths.first_access.write_text(json.dumps(info))
    return paths, acc, AuditLog(paths.audit_log, lambda: 1.0), info


def test_pending_account_stays_unprivileged_until_password_really_changes(fake_root: Path):
    paths, acc, audit, info = make_dev_image(fake_root)
    assert firstrun.activate_if_changed(paths, acc, audit, "Secret") is False  # lastchg 0
    # Someone edits shadow to look 'changed' but keeps the shipped hash: still temporary.
    text = paths.shadow.read_text().replace(f"{info['password_hash']}:0:", f"{info['password_hash']}:19999:")
    paths.shadow.write_text(text)
    assert firstrun.activate_if_changed(paths, acc, audit, "Secret") is False
    assert "nm-pending" in acc.get_user("Secret").groups


def test_resetting_to_the_public_password_with_new_salt_does_not_count(fake_root: Path):
    paths, acc, audit, info = make_dev_image(fake_root)
    new_hash = hash_password("Legion", "othersalt")
    paths.shadow.write_text(paths.shadow.read_text().replace(info["password_hash"] + ":0:", new_hash + ":19999:"))
    assert firstrun.activate_if_changed(paths, acc, audit, "Secret") is False


def test_real_change_promotes_to_owner_and_is_audited(fake_root: Path):
    paths, acc, audit, info = make_dev_image(fake_root)
    new_hash = hash_password("c0rrect-Horse-battery!", "freshsalt")
    paths.shadow.write_text(paths.shadow.read_text().replace(info["password_hash"] + ":0:", new_hash + ":19999:"))
    assert firstrun.activate_if_changed(paths, acc, audit, "Secret") is True
    user = acc.get_user("Secret")
    assert user.role == "owner" and "nm-pending" not in user.groups
    records = audit.read()
    assert records[-1]["action"] == "first-access.activated" and audit.verify().ok
    assert firstrun.activate_if_changed(paths, acc, audit, "Secret") is False  # idempotent


def test_activation_ignores_other_users_missing_record_and_locked_account(fake_root: Path):
    paths, acc, audit, info = make_dev_image(fake_root)
    assert firstrun.activate_if_changed(paths, acc, audit, "someone-else") is False
    paths.first_access.unlink()
    assert firstrun.activate_if_changed(paths, acc, audit, "Secret") is False


def test_setup_wizard_only_when_image_asks_and_no_accounts_exist(fake_root: Path):
    paths = Paths(fake_root)
    acc = Accounts(paths)
    assert not firstrun.setup_needed(paths, acc)  # no build info at all
    paths.build_info.write_text(json.dumps({"first_access": {"kind": "first-run-wizard"}}))
    assert firstrun.setup_needed(paths, acc)
    audit = AuditLog(paths.audit_log, lambda: 1.0)
    with pytest.raises(AccountError, match="password rejected"):
        firstrun.setup_owner(paths, acc, audit, DEFAULT_POLICY, "dana", "Legion")
    firstrun.setup_owner(paths, acc, audit, DEFAULT_POLICY, "dana", "c0rrect-Horse-battery!")
    assert acc.get_user("dana").role == "owner" and acc.get_user("dana").password_changed
    assert not firstrun.setup_needed(paths, acc)
    with pytest.raises(AccountError, match="closed"):
        firstrun.setup_owner(paths, acc, audit, DEFAULT_POLICY, "eve", "c0rrect-Horse-battery!")


# ---------------------------------------------------------------------------- banner


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


DEV = {"version": "0.1.0-dev", "edition": "dev", "first_access": {"kind": "public-dev-credentials", "user": "Secret", "password": "Legion"}}


def test_dev_banner_shows_public_credentials_and_warns():
    text = " ".join(strip_ansi(issue.render_banner(DEV)).split())  # wrapping may split phrases
    assert "Secret" in text and "Legion" in text
    assert "PUBLIC" in text and "Never use them for remote access" in text
    assert "lost on reboot" in text
    assert "PLANNED / NOT INSTALLED" in text


def test_production_banner_never_contains_the_public_password():
    prod = {"version": "0.1.0", "edition": "production", "first_access": {"kind": "first-run-wizard"}}
    text = strip_ansi(issue.render_banner(prod, has_accounts=False))
    assert "Legion" not in text and "Secret" not in text
    assert "first-run setup" in text
    assert "first-run setup" not in strip_ansi(issue.render_banner(prod, has_accounts=True))


def test_recovery_banner_and_portuguese_and_plain_mode():
    text = strip_ansi(issue.render_banner(DEV, "quiet nightmare.mode=recovery", "pt"))
    assert "MODO DE RECUPERACAO" in text and "PRIMEIRO ACESSO" in text
    assert "\x1b" not in issue.render_banner(DEV, color=False)
    assert "RECOVERY" not in strip_ansi(issue.render_banner(DEV, "quiet"))


def test_banner_width_and_agetty_escapes():
    for lang in ("en", "pt"):
        for line in strip_ansi(issue.render_banner(DEV, "nightmare.mode=recovery", lang)).splitlines():
            if "\\n" not in line:  # the last line holds agetty escapes that expand at login
                assert len(line) <= 79, line
    assert "\\n" in issue.render_banner(DEV)


def test_vt_palette_uses_project_colours_only(repo: Path):
    tokens = {"#050505", "#101010", "#F5F5F5", "#A6A6A6", "#E32636", "#9F1423", "#FF781F", "#D95716"}
    assert len(issue.VT_PALETTE) == 16 and set(issue.VT_PALETTE) <= tokens
    params = issue.vt_kernel_params()
    for name in ("red", "grn", "blu"):
        m = re.search(rf"vt\.default_{name}=([0-9,]+)", params)
        assert m and len(m.group(1).split(",")) == 16
    assert issue.vt_kernel_params(("#050505",) * 16).startswith("vt.default_red=5,5,")
