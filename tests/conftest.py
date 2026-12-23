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


# ---- identity fixtures -------------------------------------------------------------------------

import io  # noqa: E402


@pytest.fixture
def fake_root(tmp_path: Path) -> Path:
    """A minimal system root: enough for shadow-utils (--root) and the identity library."""
    root = tmp_path / "root"
    (root / "etc" / "nightmare" / "mfa").mkdir(parents=True)
    (root / "home").mkdir()
    (root / "run").mkdir()
    (root / "var" / "lib" / "nightmare").mkdir(parents=True)
    (root / "usr" / "share" / "nightmare").mkdir(parents=True)
    (root / "etc" / "login.defs").write_text(
        "UID_MIN 1000\nUID_MAX 60000\nGID_MIN 1000\nGID_MAX 60000\nSYS_UID_MIN 400\nSYS_UID_MAX 999\n"
        "SYS_GID_MIN 400\nSYS_GID_MAX 999\nCREATE_HOME yes\nUSERGROUPS_ENAB yes\nENCRYPT_METHOD SHA512\n"
        "HOME_MODE 0700\nUMASK 077\nPASS_MAX_DAYS 99999\nPASS_MIN_DAYS 0\nPASS_WARN_AGE 7\n"
    )
    (root / "etc" / "passwd").write_text("root:x:0:0:root:/root:/usr/bin/bash\nnobody:x:65534:65534:Nobody:/:/usr/bin/nologin\n")
    (root / "etc" / "shadow").write_text("root:!*:19000::::::\nnobody:!*:19000::::::\n")
    (root / "etc" / "group").write_text(
        "root:x:0:\nnobody:x:65534:\nnm-owner:x:930:\nnm-admin:x:931:\nnm-operator:x:932:\nnm-analyst:x:933:\nnm-auditor:x:934:\nnm-user:x:935:\nnm-pending:x:939:\n"
        "systemd-journal:x:190:\n"
    )
    (root / "etc" / "gshadow").write_text("root:::\nnobody:::\nnm-owner:!::\nnm-admin:!::\nnm-operator:!::\nnm-analyst:!::\nnm-auditor:!::\nnm-user:!::\nnm-pending:!::\nsystemd-journal:!::\n")
    for f, mode in (("passwd", 0o644), ("group", 0o644), ("shadow", 0o600), ("gshadow", 0o600)):
        (root / "etc" / f).chmod(mode)
    return root


class ScriptedPrompter:
    """Answers prompts from a list; records what was asked. Fails loudly if it runs dry."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []

    def _next(self, prompt: str) -> str:
        self.asked.append(prompt)
        if not self.answers:
            raise AssertionError(f"unexpected prompt: {prompt!r}")
        return self.answers.pop(0)

    ask = secret = _next


@pytest.fixture
def prompter():
    return ScriptedPrompter


@pytest.fixture
def run_cli(fake_root: Path):
    """Call the real CLI entry point in-process with an injected root, clock, prompter."""
    from nightmare_identity import cli

    clock = {"now": 1_800_000_000.0}

    def call(*argv: str, prog: str = "nightmare-owner", answers: tuple[str, ...] = (), euid: int = 0, uid: int = 0, env: dict | None = None):
        out = io.StringIO()
        p = ScriptedPrompter(*answers)
        full_env = {"NM_LANG": "en", **(env or {})}
        args = list(argv)
        if prog == "nightmare-owner" or prog == "nightmare":
            args = ["--root", str(fake_root), *args] if "session-hook" not in args else args
        code = cli.main(args, prog=prog, env=full_env, prompter=p, clock=lambda: clock["now"], euid=euid, uid=uid, out=out)
        return code, out.getvalue(), p

    call.clock = clock  # type: ignore[attr-defined]
    return call
