import re
import subprocess

from nightmare_identity import ids
from nightmare_identity.accounts import Accounts
from nightmare_identity.paths import Paths

PW = "Correct-Horse-9!battery"


def test_new_ids_have_the_format_and_do_not_repeat():
    seen = {ids.new_id() for _ in range(500)}
    assert len(seen) == 500 and all(ids.ID_RE.match(i) for i in seen)


def test_each_created_account_gets_its_own_stable_id(fake_root):
    acc = Accounts(Paths(fake_root))
    acc.create_user("alice", "owner", PW)
    acc.create_user("bob", "operator", PW)
    reg = ids.IdRegistry(Paths(fake_root))
    a, b = reg.get("alice"), reg.get("bob")
    assert a and b and a != b and reg.ensure("alice") == a
    assert reg.find(b) == "bob" and reg.address("bob") == "bob@nightmare.local"


def test_deleted_account_id_is_retired_never_reused(fake_root):
    acc = Accounts(Paths(fake_root))
    acc.create_user("alice", "owner", PW)
    acc.create_user("bob", "operator", PW)
    reg = ids.IdRegistry(Paths(fake_root))
    old = reg.get("bob")
    acc.delete_user("bob")
    assert reg.get("bob") is None and reg.find(old) is None
    acc.create_user("bob", "operator", PW)
    assert reg.get("bob") != old


def test_cli_shows_and_finds_the_id(fake_root, run_cli):
    acc = Accounts(Paths(fake_root))
    acc.create_user("alice", "owner", PW)
    rc, out, _ = run_cli("users", "show", "alice", env={"SUDO_UID": "1000"})
    nid = re.search(r"nightmare id: (NM-\S+)", out).group(1)
    assert rc == 0 and "planned, no mail service yet" in out
    rc, out, _ = run_cli("users", "find-id", nid, env={"SUDO_UID": "1000"})
    assert rc == 0 and out.strip() == "alice"


def test_ids_ensure_covers_every_account_and_the_unit_is_enabled(fake_root, run_cli):
    from pathlib import Path
    acc = Accounts(Paths(fake_root))
    acc.create_user("alice", "owner", PW)
    (fake_root / "var/lib/nightmare/account-ids.json").unlink()
    rc, _, _ = run_cli("ids", "ensure", env={"SUDO_UID": "1000"})
    assert rc == 0 and ids.IdRegistry(Paths(fake_root)).get("alice")
    root = Path(__file__).resolve().parents[2] / "identity/airootfs/etc/systemd/system"
    assert (root / "multi-user.target.wants/nightmare-ids.service").is_symlink()
    assert "ids ensure" in (root / "nightmare-ids.service").read_text()


def test_login_id_is_written_to_the_full_name_once(fake_root):
    calls = []

    def runner(cmd, stdin=None):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    system = Paths(fake_root)
    acc = Accounts(system, runner)
    system.passwd.write_text("ana:x:1000:1000:Ana Souza,room 1:/home/ana:/usr/bin/bash\n")
    assert acc.tag_login_id("ana", "NM-1111-2222-3333") is True
    assert calls[-1][-3:] == ["--comment", "Ana Souza NM-1111-2222-3333,room 1", "ana"]
    system.passwd.write_text("ana:x:1000:1000:Ana Souza NM-1111-2222-3333:/home/ana:/usr/bin/bash\n")
    assert acc.tag_login_id("ana", "NM-1111-2222-3333") is False
