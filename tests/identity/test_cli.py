"""The Owner Console and the public command, driven in-process against a fake root."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from nightmare_identity import cli, totp
from nightmare_identity.accounts import Accounts
from nightmare_identity.audit import AuditLog
from nightmare_identity.paths import Paths

SECRET = b"12345678901234567890"
PW = "Tmp-Pass_1234567"


@pytest.fixture
def system(fake_root: Path, monkeypatch):
    """alice (owner, uid 1000) and bob (operator, uid 1001) exist; TOTP secrets are deterministic."""
    acc = Accounts(Paths(fake_root))
    acc.create_user("alice", "owner", PW)
    acc.create_user("bob", "operator", PW)
    monkeypatch.setattr(totp, "new_secret", lambda nbytes=20: SECRET)
    return acc


ALICE = {"SUDO_UID": "1000"}
BOB = {"SUDO_UID": "1001"}


def code(run_cli) -> str:
    return totp.totp(SECRET, run_cli.clock["now"])


def enroll_alice(run_cli) -> None:
    rc, out, _ = run_cli("mfa", "enroll", env=ALICE, answers=(code(run_cli),))
    assert rc == 0, out
    run_cli.clock["now"] += 30  # the enrolment code is burnt; the next step has a fresh one


def test_status_works_without_root(system, run_cli):
    rc, out, _ = run_cli("status", euid=1000, uid=1000)
    assert rc == 0 and "user: alice" in out and "role: owner" in out


def test_everything_else_needs_root(system, run_cli):
    rc, out, _ = run_cli("users", "list", euid=1000, uid=1000)
    assert rc == 1 and "must run as root" in out


def test_users_list_shows_roles_and_mfa(system, run_cli):
    rc, out, _ = run_cli("users", "list", env=ALICE)
    assert rc == 0
    assert "alice" in out and "owner" in out and "bob" in out and "operator" in out


def test_operator_is_denied_by_role_and_the_denial_is_audited(system, run_cli, fake_root):
    rc, out, _ = run_cli("users", "add", "eve", "--role", "admin", env=BOB)
    assert rc == 1 and "denied" in out
    last = AuditLog(Paths(fake_root).audit_log).read()[-1]
    assert (last["actor"], last["action"], last["outcome"]) == ("bob", "identity.manage", "denied")


def test_sensitive_operation_refused_until_a_second_factor_is_enrolled(system, run_cli, fake_root):
    rc, out, _ = run_cli("users", "add", "eve", "--role", "admin", env=ALICE)
    assert rc == 1 and "second factor" in out
    assert Accounts(Paths(fake_root)).get_user("eve") is None


def test_enroll_requires_a_valid_code_and_saves_nothing_otherwise(system, run_cli, fake_root):
    rc, out, _ = run_cli("mfa", "enroll", env=ALICE, answers=("000000",))
    assert rc == 1 and "nothing was saved" in out
    assert not (Paths(fake_root).mfa_dir / "alice.totp").exists()


def test_enroll_writes_private_file_and_shows_recovery_codes_once(system, run_cli, fake_root):
    rc, out, _ = run_cli("mfa", "enroll", env=ALICE, answers=(code(run_cli),))
    assert rc == 0
    f = Paths(fake_root).mfa_dir / "alice.totp"
    assert stat.S_IMODE(f.stat().st_mode) == 0o400
    assert totp.b32encode(SECRET) in out and "otpauth://totp/" in out
    recovery = [ln.strip() for ln in out.splitlines() if ln.strip().isdigit() and len(ln.strip()) == 8]
    assert len(recovery) == 5
    again, out2, _ = run_cli("mfa", "enroll", env=ALICE)
    assert again == 1 and "already exists" in out2


def test_full_owner_flow_add_user_with_mfa_replay_protection_and_confirmation(system, run_cli, fake_root):
    enroll_alice(run_cli)
    # Wrong confirmation text: nothing changes.
    rc, out, _ = run_cli("users", "add", "eve", "--role", "admin", env=ALICE, answers=(code(run_cli), "yes"))
    assert rc == 1 and "did not match" in out
    assert Accounts(Paths(fake_root)).get_user("eve") is None
    # The same code cannot be used twice (replay): the first check above burnt it. End the cached
    # session first, otherwise the recent second factor would be remembered (tested further down).
    run_cli("session", "end", env=ALICE)
    rc, out, _ = run_cli("users", "add", "eve", "--role", "admin", env=ALICE, answers=(code(run_cli),) * 3)
    assert rc == 1 and "second factor rejected" in out
    run_cli.clock["now"] += 30
    rc, out, _ = run_cli("users", "add", "eve", "--role", "admin", env=ALICE, answers=(code(run_cli), "ADD eve AS admin"))
    assert rc == 0, out
    eve = Accounts(Paths(fake_root)).get_user("eve")
    assert eve and eve.role == "admin" and not eve.password_changed
    temp = out.split("changed at first login): ")[1].strip()
    assert len(temp) == 20
    # The temporary password is shown once on screen and never written to the audit log.
    assert temp not in Paths(fake_root).audit_log.read_text()
    # A recent second factor is remembered for the session window: no new code needed.
    rc, out, _ = run_cli("users", "lock", "eve", env=ALICE, answers=("LOCK eve",))
    assert rc == 0 and Accounts(Paths(fake_root)).get_user("eve").locked
    # ... but it expires.
    run_cli.clock["now"] += 301
    rc, out, p = run_cli("users", "unlock", "eve", env=ALICE, answers=(code(run_cli), "UNLOCK eve"))
    assert rc == 0 and len(p.asked) == 2
    assert AuditLog(Paths(fake_root).audit_log).verify().ok


def test_three_wrong_codes_are_audited_as_failures(system, run_cli, fake_root):
    enroll_alice(run_cli)
    rc, out, _ = run_cli("users", "lock", "bob", env=ALICE, answers=("111111", "222222", "333333"))
    assert rc == 1 and "rejected" in out
    fails = [r for r in AuditLog(Paths(fake_root).audit_log).read() if r["action"] == "mfa.verify" and r["outcome"] == "fail"]
    assert len(fails) == 3


def test_scratch_code_works_once(system, run_cli, fake_root):
    rc, out, _ = run_cli("mfa", "enroll", env=ALICE, answers=(code(run_cli),))
    scratch = [ln.strip() for ln in out.splitlines() if ln.strip().isdigit() and len(ln.strip()) == 8][0]
    rc, out, _ = run_cli("users", "lock", "bob", env=ALICE, answers=(scratch, "LOCK bob"))
    assert rc == 0
    run_cli.clock["now"] += 400
    rc, out, _ = run_cli("users", "unlock", "bob", env=ALICE, answers=(scratch, scratch, scratch))
    assert rc == 1


def test_cannot_lock_or_demote_the_last_owner_through_the_console(system, run_cli):
    enroll_alice(run_cli)
    rc, out, _ = run_cli("users", "lock", "alice", env=ALICE, answers=(code(run_cli), "LOCK alice"))
    assert rc == 1 and "last active owner" in out
    rc, out, _ = run_cli("users", "role", "alice", "admin", env=ALICE, answers=("ROLE alice admin",))
    assert rc == 1 and "last active owner" in out


def test_role_change_and_delete(system, run_cli, fake_root):
    enroll_alice(run_cli)
    rc, out, _ = run_cli("users", "role", "bob", "admin", env=ALICE, answers=(code(run_cli), "ROLE bob admin"))
    assert rc == 0 and Accounts(Paths(fake_root)).get_user("bob").role == "admin"
    rc, out, _ = run_cli("users", "delete", "bob", "--remove-home", env=ALICE, answers=("DELETE bob",))
    assert rc == 0 and Accounts(Paths(fake_root)).get_user("bob") is None


def test_mfa_reset_validates_name_before_doing_anything(system, run_cli, fake_root):
    victim = fake_root / "etc" / "passwd"
    rc, out, _ = run_cli("mfa", "reset", "../../passwd", env=ALICE)
    assert rc == 1 and victim.exists()


def test_mfa_reset_removes_totp_and_fido2_entries(system, run_cli, fake_root):
    enroll_alice(run_cli)
    paths = Paths(fake_root)
    (paths.mfa_dir / "bob.totp").write_text("X")
    paths.u2f_mappings.write_text("bob:cred1\nalice:cred2\n")
    rc, out, _ = run_cli("mfa", "reset", "bob", env=ALICE, answers=(code(run_cli), "RESET bob"))
    assert rc == 0 and "totp" in out and "fido2" in out
    assert not (paths.mfa_dir / "bob.totp").exists()
    assert paths.u2f_mappings.read_text() == "alice:cred2\n"


def test_fido2_enroll_with_stub_tool(system, run_cli, fake_root, tmp_path):
    tool = tmp_path / "pamu2fcfg"
    tool.write_text("#!/bin/sh\necho 'alice:KEYHANDLE,PUBKEY,es256,+presence'\n")
    tool.chmod(0o755)
    rc, out, _ = run_cli("mfa", "fido2-enroll", "--tool", str(tool), env=ALICE)
    assert rc == 0, out
    assert Paths(fake_root).u2f_mappings.read_text().startswith("alice:KEYHANDLE")
    bad = tmp_path / "broken"
    bad.write_text("#!/bin/sh\necho oops >&2\nexit 1\n")
    bad.chmod(0o755)
    rc, out, _ = run_cli("mfa", "fido2-enroll", "--tool", str(bad), env=ALICE)
    assert rc == 1 and "failed" in out
    rc, out, _ = run_cli("mfa", "status", env=ALICE)
    assert "FIDO2: enrolled" in out and "TOTP: not enrolled" in out


def test_audit_show_verify_anchor_and_truncation_detection(system, run_cli, fake_root):
    enroll_alice(run_cli)
    for _ in range(2):
        run_cli("users", "lock", "bob", env=ALICE, answers=(code(run_cli), "LOCK bob"))
        run_cli("users", "unlock", "bob", env=ALICE, answers=("UNLOCK bob",))
    rc, out, _ = run_cli("audit", "show", "-n", "3", env=ALICE)
    assert rc == 0 and len(out.strip().splitlines()) == 3
    rc, out, _ = run_cli("audit", "anchor", env=ALICE)
    assert rc == 0 and "anchored" in out
    rc, out, _ = run_cli("audit", "verify", env=ALICE)
    assert rc == 0 and "matches the anchored head" in out
    log = Paths(fake_root).audit_log
    lines = log.read_text().splitlines()
    log.write_text("\n".join(lines[:-1]) + "\n")  # drop the newest record
    rc, out, _ = run_cli("audit", "verify", env=ALICE)
    assert rc == 2 and "BROKEN" in out and "truncated" in out


def test_audit_detects_edited_record(system, run_cli, fake_root):
    enroll_alice(run_cli)
    log = Paths(fake_root).audit_log
    log.write_text(log.read_text().replace('"alice"', '"mallory"', 1))
    rc, out, _ = run_cli("audit", "verify", env=ALICE)
    assert rc == 2 and "BROKEN" in out


def test_audit_export_needs_confirmation_and_is_private(system, run_cli, tmp_path):
    enroll_alice(run_cli)
    target = tmp_path / "export.jsonl"
    rc, _, _ = run_cli("audit", "export", str(target), env=ALICE, answers=(code(run_cli), "nope"))
    assert rc == 1 and not target.exists()
    rc, out, _ = run_cli("audit", "export", str(target), env=ALICE, answers=("EXPORT AUDIT",))  # factor still recent
    assert rc == 0 and stat.S_IMODE(target.stat().st_mode) == 0o600
    assert json.loads(target.read_text().splitlines()[0])["seq"] == 1


def test_policy_show_is_valid_json_with_the_floors(system, run_cli):
    rc, out, _ = run_cli("policy", env=ALICE)
    data = json.loads(out)
    assert rc == 0 and data["password"]["min_length"] >= 12 and "identity.manage" in data["mfa"]["required_for"]


def test_a_weakened_policy_file_stops_the_console(system, run_cli, fake_root, capsys):
    Paths(fake_root).policy_file.write_text(json.dumps({"schema": 1, "password": {"min_length": 4}}))
    rc, out, _ = run_cli("users", "list", env=ALICE)
    assert rc == 2
    assert "policy error" in capsys.readouterr().err


def test_session_start_status_end(system, run_cli):
    enroll_alice(run_cli)
    rc, out, _ = run_cli("session", "start", env=ALICE, answers=(code(run_cli),))
    assert rc == 0 and "elevated session open" in out
    rc, out, _ = run_cli("session", "status", env=ALICE)
    assert "second factor recent" in out
    rc, out, _ = run_cli("session", "end", env=ALICE)
    rc, out, _ = run_cli("session", "status", env=ALICE)
    assert "no elevated session" in out


def test_setup_needed_exit_codes_and_wizard(fake_root, run_cli, monkeypatch):
    paths = Paths(fake_root)
    assert run_cli("setup", "--needed")[0] == 1  # dev/unknown image: no wizard
    paths.build_info.write_text(json.dumps({"first_access": {"kind": "first-run-wizard"}}))
    assert run_cli("setup", "--needed")[0] == 0
    rc, out, _ = run_cli("setup", "--console", answers=("Bad Name", "dana", "short", "c0rrect-Horse-battery!", "mismatch", "c0rrect-Horse-battery!", "c0rrect-Horse-battery!"))
    assert rc == 0, out
    assert "use lowercase" in out and "at least 12" in out and "passwords differ" in out
    assert Accounts(paths).get_user("dana").role == "owner"
    assert run_cli("setup", "--needed")[0] == 1  # closed after the first account
    assert run_cli("setup", "--console")[0] == 0


def test_session_hook_promotes_only_after_a_real_password_change(fake_root, run_cli):
    from tests.identity.test_accounts_sessions_firstrun import make_dev_image  # type: ignore[import-not-found]
    from nightmare_identity.accounts import hash_password
    import argparse
    import io

    paths, acc, audit, info = make_dev_image(fake_root)
    ctx_args = argparse.Namespace(root=str(fake_root))

    def hook(user: str) -> None:
        ctx = cli.build_context(ctx_args, {"PAM_TYPE": "open_session", "PAM_USER": user}, cli.Prompter(), lambda: 1.0, cli.default_runner, 0, 0, io.StringIO())
        assert cli.cmd_session_hook(ctx, ctx_args) == 0

    hook("Secret")
    assert acc.get_user("Secret").role == "pending"
    new_hash = hash_password("c0rrect-Horse-battery!", "freshsalt")
    paths.shadow.write_text(paths.shadow.read_text().replace(info["password_hash"] + ":0:", new_hash + ":19999:"))
    hook("Secret")
    assert acc.get_user("Secret").role == "owner"


def test_session_hook_never_fails_a_login_and_ignores_other_pam_types(fake_root):
    import argparse
    import io

    args = argparse.Namespace(root=str(fake_root))  # no first-access record, no policy: must still return 0
    for env in ({"PAM_TYPE": "close_session", "PAM_USER": "x"}, {"PAM_TYPE": "open_session"}, {}):
        ctx = cli.build_context(args, env, cli.Prompter(), lambda: 1.0, cli.default_runner, 0, 0, io.StringIO())
        assert cli.cmd_session_hook(ctx, args) == 0


# ------------------------------------------------------------------------------ public command


def test_banner_stdout_and_file(system, run_cli, fake_root, tmp_path):
    Paths(fake_root).build_info.write_text(json.dumps({"version": "0.1.0-dev", "edition": "dev", "first_access": {"kind": "public-dev-credentials", "user": "Secret", "password": "Legion"}}))
    rc, out, _ = run_cli("banner", "--no-color", prog="nightmare")
    assert rc == 0 and "Legion" in out and "\x1b" not in out
    target = tmp_path / "run" / "nightmare" / "issue"
    rc, out, _ = run_cli("banner", "--write", str(target), prog="nightmare")
    assert rc == 0 and out == "" and target.read_text().startswith("\n")
    assert stat.S_IMODE(target.stat().st_mode) == 0o644


def test_about_and_modules_are_honest(run_cli):
    rc, out, _ = run_cli("about", prog="nightmare")
    assert "NIGHTMARE AI - PLANNED / NOT INSTALLED" in out and "BUILD FROM ZERO" in out
    rc, out, _ = run_cli("modules", prog="nightmare")
    lines = {ln.split()[0]: ln.split()[1] for ln in out.splitlines()}
    assert lines["ai-future"] == "PARTIAL" and lines["government"] == "PARTIAL"
    assert set(lines.values()) <= {"PARTIAL", "PLANNED"}  # nothing is claimed as complete


def test_launchers_run_in_isolated_mode(repo: Path, tmp_path: Path):
    """The shipped launchers (as installed: python -I, fixed sys.path) start and print help."""
    import subprocess
    import sys

    lib = repo / "identity" / "src"
    for name in ("nightmare", "nightmare-owner"):
        src = (repo / "identity" / "airootfs" / "usr" / "bin" / name).read_text().replace("/usr/lib/nightmare/python", str(lib))
        script = tmp_path / name
        script.write_text(src.replace("#!/usr/bin/python3 -I", f"#!{sys.executable} -I"))
        proc = subprocess.run([sys.executable, "-I", str(script), "--help"], capture_output=True, text=True, env={"PYTHONPATH": "/nonexistent"})
        assert proc.returncode == 0 and "usage:" in proc.stdout
    assert (repo / "identity" / "airootfs" / "usr" / "bin" / "nightmare-owner").stat().st_mode & stat.S_IXUSR


def test_module_readmes_match_the_status_the_cli_reports(repo: Path):
    """The honest module table and the module READMEs must not drift apart."""
    from nightmare_identity.modules import MODULES

    for m in MODULES:
        readme = repo / m.name / "README.md"
        assert readme.is_file(), f"module {m.name} has no README"
        text = readme.read_text()
        assert f"Status: {m.status}" in text, f"{m.name}: README status differs from modules.py"
        for heading in ("Responsibility:", "Dependencies:", "Interfaces:", "Tests:", "Rules and limits:"):
            assert heading in text, f"{m.name}: README lacks {heading}"
    assert "NIGHTMARE AI - PLANNED / NOT INSTALLED" in (repo / "ai-future/README.md").read_text()


def test_login_uid_beats_a_forged_sudo_uid(system, run_cli, fake_root):
    """`sudo env SUDO_UID=0 nightmare-owner ...` must not turn bob into root/owner."""
    import argparse
    import io

    args = argparse.Namespace(root=str(fake_root))
    ctx = cli.build_context(args, {"SUDO_UID": "0"}, cli.Prompter(), lambda: 1.0, cli.default_runner, 0, 0, io.StringIO(), loginuid=1001)
    assert ctx.actor == "bob" and ctx.actor_role.name == "operator"
    ctx = cli.build_context(args, {"SUDO_UID": "0"}, cli.Prompter(), lambda: 1.0, cli.default_runner, 0, 0, io.StringIO(), loginuid=None)
    assert ctx.actor == "root"  # fallback only where no login uid exists


def test_audit_export_refuses_symlinks_and_existing_files(system, run_cli, tmp_path: Path):
    enroll_alice(run_cli)
    victim = tmp_path / "victim"
    victim.write_text("keep")
    link = tmp_path / "link"
    link.symlink_to(victim)
    for target in (link, victim):
        rc, out, _ = run_cli("audit", "export", str(target), env=ALICE, answers=(code(run_cli), "EXPORT AUDIT"))
        assert rc == 1
    assert victim.read_text() == "keep"


def test_users_list_is_paged_and_show_gives_details(system, run_cli):
    rc, out, _ = run_cli("users", "list", "--limit", "1", env=ALICE)
    assert rc == 0 and "alice" in out and "bob" not in out and "--offset 1" in out
    rc, out, _ = run_cli("users", "list", "--limit", "1", "--offset", "1", env=ALICE)
    assert "bob" in out and "alice" not in out
    rc, out, _ = run_cli("users", "show", "bob", env=ALICE)
    assert rc == 0 and "operator" in out and "nm-operator" in out
    rc, out, _ = run_cli("users", "show", "ghost-user", env=ALICE)
    assert rc == 1 and "no such user" in out


def test_gui_is_read_only_token_guarded_and_needs_authorization(system, run_cli, monkeypatch):
    import threading
    import urllib.error
    import urllib.request

    from nightmare_identity import consolegui

    seen = {}
    real = consolegui.make_server

    def fake(ctx, port=0, token=None):
        srv, tok = real(ctx, 0, "tok")
        seen["srv"] = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        class Stop:
            server_address = srv.server_address

            def serve_forever(self):
                seen["data"] = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/tok/api/overview").read()
                seen["page"] = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/tok/").read()
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/bad/api/overview")
                except urllib.error.HTTPError as e:
                    seen["bad"] = e.code
                try:
                    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/tok/api/overview", b"{}", method="POST"))
                except urllib.error.HTTPError as e:
                    seen["post"] = e.code
                raise KeyboardInterrupt
        return Stop(), tok

    monkeypatch.setattr(consolegui, "make_server", fake)
    rc, out, _ = run_cli("gui", "--no-open", env=BOB)
    assert rc == 1 and "denied" in out and "data" not in seen  # an operator never reaches the page
    rc, out, _ = run_cli("gui", "--no-open", env=ALICE)
    seen["srv"].shutdown()
    assert rc == 0, out
    data = json.loads(seen["data"])
    assert {u["name"] for u in data["users"]} == {"alice", "bob"} and all(u["id"].startswith("NM-") for u in data["users"])
    assert data["audit"]["ok"] is True
    assert b"somente leitura" in seen["page"] and seen["bad"] == 404 and seen["post"] == 405
    assert b"Shadows" not in seen["page"] and b"<input" not in seen["page"]


def test_claim_creates_the_first_owner_once_with_the_typed_password(system, run_cli, monkeypatch):
    import io
    import sys as _sys

    def claim(data, env):
        monkeypatch.setattr(_sys, "stdin", io.StringIO(json.dumps(data)))
        return run_cli("claim", env=env)

    good = {"name": "carol", "email": "Carol@Example.org", "password": "Tr0vão-azul-9912!"}
    rc, out, _ = claim(good, ALICE)  # the fixture already has an owner
    assert rc == 1 and "já tem uma conta de dono" in out
    data = {"name": "dona", "email": "Dona@Example.org", "password": "Tr0vão-azul-9912!"}
    acc = system
    acc.create_user("dave", "admin", PW)
    for name in ("alice",):  # leave the machine without an owner
        acc.run(["usermod", "--root", str(acc.paths.root), "--groups", "nm-user", name], None)
    rc, out, _ = claim(data, {"SUDO_UID": str(acc.get_user("dave").uid)})
    assert rc == 0, out
    assert acc.get_user("dona").role == "owner"
    assert "dona@example.org" in acc.paths.passwd.read_text()
