"""Shared fixtures. Tests never touch the network and never write outside tmp_path."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
NM = REPO / "scripts" / "nm.py"


@pytest.fixture(scope="session")
def repo() -> Path:
    return REPO


def run_nm(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run the CLI exactly as a user would: isolated interpreter, own process."""
    import os

    full_env = {**os.environ, **(env or {})}
    return subprocess.run(
        [sys.executable, "-I", str(NM), *args],
        capture_output=True,
        text=True,
        env=full_env,
        check=False,
    )


@pytest.fixture
def nm():
    return run_nm
