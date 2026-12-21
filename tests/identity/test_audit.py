from __future__ import annotations

import json
import os
import stat
import threading

import pytest

from nightmare_identity.audit import GENESIS, AuditLog


@pytest.fixture
def log(tmp_path):
    clock = iter(range(1_800_000_000, 1_800_100_000))
    return AuditLog(tmp_path / "var" / "log" / "audit.jsonl", clock=lambda: next(clock))


def fill(log, n=5):
    for i in range(n):
        log.append("alice", "users.add", f"user{i}", detail={"role": "analyst"})


def test_chain_links_and_verifies(log):
    fill(log)
    records = log.read()
    assert [r["seq"] for r in records] == [1, 2, 3, 4, 5]
    assert records[0]["prev"] == GENESIS
    assert all(records[i]["prev"] == records[i - 1]["hash"] for i in range(1, 5))
    result = log.verify()
    assert result.ok and result.count == 5


def test_empty_log_verifies(log):
    assert log.verify().ok and log.head() == (0, GENESIS)


def test_file_is_private(log):
    fill(log, 1)
    assert stat.S_IMODE(os.stat(log.path).st_mode) == 0o600


def rewrite(log, fn):
    lines = log.path.read_text().splitlines()
    log.path.write_text("\n".join(fn(lines)) + "\n")


def test_detects_edited_record(log):
    fill(log)
    rewrite(log, lambda ls: [ls[0], ls[1].replace("user1", "evil"), *ls[2:]])
    result = log.verify()
    assert not result.ok and result.first_bad_line == 2 and "hash" in result.reason


def test_detects_deleted_record(log):
    fill(log)
    rewrite(log, lambda ls: [ls[0], ls[1], ls[3], ls[4]])
    result = log.verify()
    assert not result.ok and result.first_bad_line == 3


def test_detects_reordered_records(log):
    fill(log)
    rewrite(log, lambda ls: [ls[0], ls[2], ls[1], *ls[3:]])
    assert not log.verify().ok


def test_detects_forged_rehash_chain_start(log):
    fill(log, 3)
    recs = log.read()
    recs[0]["actor"] = "mallory"
    # recompute only that record's hash: the next record's prev link must now fail
    from nightmare_identity.audit import chain_hash

    body = {k: v for k, v in recs[0].items() if k != "hash"}
    recs[0]["hash"] = chain_hash(GENESIS, body)
    log.path.write_text("\n".join(json.dumps(r, sort_keys=True) for r in recs) + "\n")
    result = log.verify()
    assert not result.ok and result.first_bad_line == 2


def test_truncation_needs_the_anchor(log, tmp_path):
    fill(log)
    anchor = tmp_path / "audit.anchor"
    head = log.write_anchor(anchor)
    assert AuditLog.read_anchor(anchor) == head
    rewrite(log, lambda ls: ls[:3])
    assert log.verify().ok  # the file alone cannot show that the tail is missing
    result = log.verify(expected_head=head)
    assert not result.ok and "truncated" in result.reason


def test_append_after_verify_keeps_chain(log):
    fill(log, 2)
    log.append("bob", "audit.verify")
    assert log.verify().ok and log.head()[0] == 3


@pytest.mark.parametrize("key", ["password", "new_secret", "token", "otp_code", "password_hash", "api_key"])
def test_secret_looking_detail_keys_are_refused(log, key):
    with pytest.raises(ValueError):
        log.append("alice", "x", detail={key: "v"})
    with pytest.raises(ValueError):
        log.append("alice", "x", detail={"nested": {key: "v"}})
    assert log.read() == []


def test_concurrent_appends_stay_consistent(log):
    def worker(n):
        for i in range(20):
            log.append(f"w{n}", "tick", detail={"i": i})

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    result = log.verify()
    assert result.ok and result.count == 80
