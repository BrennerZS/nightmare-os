"""The 5,000,000,000 byte rule: the build must FAIL above it, pass at or below it."""

from __future__ import annotations

import json

import pytest

from nightmare_build import sizegate
from nightmare_build.config import PROJECT_MAX_BYTES

LIMIT = 5_000_000_000


def sparse(path, size: int):
    with open(path, "wb") as fh:
        fh.truncate(size)
    return path


def test_project_limit_is_five_billion_bytes():
    assert PROJECT_MAX_BYTES == LIMIT


@pytest.mark.parametrize(
    ("size", "status", "exit_code"),
    [
        (1, "ok", 0),
        (LIMIT - 1, "ok", 0),
        (LIMIT, "ok", 0),  # inclusive: exactly 5,000,000,000 bytes is allowed
        (LIMIT + 1, "too_big", 3),
        (LIMIT * 2, "too_big", 3),
    ],
)
def test_boundaries(tmp_path, size, status, exit_code):
    iso = sparse(tmp_path / "x.iso", size)
    result = sizegate.check_iso_size(iso, LIMIT)
    assert result.status == status
    assert result.exit_code() == exit_code
    assert result.ok is (status == "ok")


def test_missing_and_empty_and_directory(tmp_path):
    assert sizegate.check_iso_size(tmp_path / "nope.iso", LIMIT).exit_code() == 4
    empty = tmp_path / "empty.iso"
    empty.touch()
    assert sizegate.check_iso_size(empty, LIMIT).exit_code() == 5
    assert sizegate.check_iso_size(tmp_path, LIMIT).exit_code() == 5


def test_warning_band_is_reported_but_still_passes(tmp_path):
    iso = sparse(tmp_path / "x.iso", int(LIMIT * 0.95))
    result = sizegate.check_iso_size(iso, LIMIT, warn_ratio=0.92)
    assert result.ok and result.near_limit
    assert "WARNING" in result.message()
    low = sizegate.check_iso_size(sparse(tmp_path / "y.iso", int(LIMIT * 0.5)), LIMIT)
    assert not low.near_limit and "WARNING" not in low.message()


def test_failure_message_states_nothing_was_removed(tmp_path):
    iso = sparse(tmp_path / "x.iso", LIMIT + 123)
    message = sizegate.check_iso_size(iso, LIMIT).message()
    assert "FAIL" in message
    assert "Nothing was removed automatically" in message
    assert "123 bytes" in message


def test_invalid_limit():
    with pytest.raises(ValueError):
        sizegate.check_iso_size("x", 0)


def test_estimate_is_never_zero_and_validates_input():
    assert sizegate.estimate_compressed(2_000_000_000, 0.5) == 1_000_000_000
    with pytest.raises(ValueError):
        sizegate.estimate_compressed(-1, 0.5)
    with pytest.raises(ValueError):
        sizegate.estimate_compressed(10, 0)


def test_format_bytes_contains_exact_number():
    assert "5000000000 bytes" in sizegate.format_bytes(LIMIT)
    assert sizegate.format_bytes(0).startswith("0.00 B")


# --- the real command line, as the build script calls it -------------------------------------


def test_cli_exit_codes(tmp_path, nm):
    ok = sparse(tmp_path / "ok.iso", LIMIT)
    big = sparse(tmp_path / "big.iso", LIMIT + 1)
    assert nm("sizegate", str(ok)).returncode == 0
    proc = nm("sizegate", str(big))
    assert proc.returncode == 3
    assert "FAIL" in proc.stderr
    assert nm("sizegate", str(tmp_path / "missing.iso")).returncode == 4


def test_cli_json_output(tmp_path, nm):
    iso = sparse(tmp_path / "ok.iso", 1234)
    proc = nm("sizegate", str(iso), "--json")
    data = json.loads(proc.stdout)
    assert data["status"] == "ok" and data["size"] == 1234 and data["margin"] == LIMIT - 1234


def test_cli_limit_can_only_be_lowered(tmp_path, nm):
    iso = sparse(tmp_path / "x.iso", 2_000)
    assert nm("sizegate", str(iso), "--limit", "1000").returncode == 3
    raised = nm("sizegate", str(iso), "--limit", str(LIMIT + 1))
    assert raised.returncode == 5
    assert "refused" in raised.stderr


def test_env_cannot_raise_the_limit(tmp_path, nm):
    iso = sparse(tmp_path / "x.iso", 10)
    proc = nm("sizegate", str(iso), env={"NM_MAX_BYTES": str(LIMIT + 1)})
    assert proc.returncode != 0
    assert "RAISE" in proc.stderr
    assert nm("sizegate", str(iso), env={"NM_MAX_BYTES": "5"}).returncode == 3
