"""nightmare-persist safety rules. Only temporary paths are used; no real device is ever named."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "core/airootfs/usr/bin/nightmare-persist"
pytestmark = pytest.mark.skipif(os.geteuid() != 0, reason="script requires root")
needs_cryptsetup = pytest.mark.skipif(not shutil.which("cryptsetup"), reason="cryptsetup missing")


def run(*args: str, env: dict | None = None, stdin: str | None = None):
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, input=stdin, env={**os.environ, **(env or {})})


def test_refuses_to_overwrite_an_existing_file(tmp_path: Path):
    f = tmp_path / "x.img"
    f.write_text("precious")
    r = run("create-file", str(f), "1G")
    assert r.returncode != 0 and "refusing to overwrite" in r.stderr and f.read_text() == "precious"


def test_rejects_bad_sizes(tmp_path: Path):
    for size in ("0G", "-1G", "10", "1T", "1.5G"):
        assert run("create-file", str(tmp_path / "n.img"), size).returncode != 0


@needs_cryptsetup
def test_dry_run_prints_the_plan_and_creates_nothing(tmp_path: Path):
    f = tmp_path / "plan.img"
    r = run("--dry-run", "create-file", str(f), "512M", env={"NM_PERSIST_CONFIRM": f"CREATE {f}"})
    assert r.returncode == 0 and "luksFormat --type luks2" in r.stdout and not f.exists()


@needs_cryptsetup
def test_wrong_confirmation_changes_nothing(tmp_path: Path):
    f = tmp_path / "c.img"
    r = run("create-file", str(f), "512M", stdin="nope\n")
    assert r.returncode != 0 and "nothing was changed" in r.stderr and not f.exists()


@needs_cryptsetup
def test_device_formatting_refuses_something_that_is_not_a_block_device(tmp_path: Path):
    (tmp_path / "file").write_text("x")
    r = run("create-device", str(tmp_path / "file"), env={"NM_PERSIST_CONFIRM": "ERASE x"})
    assert r.returncode != 0 and "not a block device" in r.stderr
