"""Tamper-evident audit log: JSON lines, each record chained to the previous one by SHA-256.

Editing, deleting or reordering any line breaks the chain from that point on. Truncating the
newest lines cannot be seen from the file alone, so ``head()`` returns the newest sequence
number and hash; keep a copy elsewhere (``anchor``) to detect that too.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

GENESIS = "0" * 64
_FORBIDDEN_KEY = re.compile(r"pass|secret|token|otp|code|hash|key", re.IGNORECASE)


def canonical(record: dict) -> str:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def chain_hash(prev: str, record: dict) -> str:
    return hashlib.sha256((prev + canonical(record)).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    count: int
    first_bad_line: int | None = None
    reason: str = ""


def _check_detail(detail: dict) -> None:
    for key, value in detail.items():
        if _FORBIDDEN_KEY.search(str(key)):
            raise ValueError(f"audit detail key {key!r} looks like a secret and is not allowed")
        if isinstance(value, dict):
            _check_detail(value)


class AuditLog:
    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(path)
        self.clock = clock

    def _last(self, fh) -> tuple[int, str]:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        if size == 0:
            return 0, GENESIS
        block = min(size, 65536)
        fh.seek(size - block)
        lines = [ln for ln in fh.read(block).decode("utf-8", "replace").splitlines() if ln.strip()]
        if not lines:
            return 0, GENESIS
        last = json.loads(lines[-1])
        return int(last["seq"]), str(last["hash"])

    def append(self, actor: str, action: str, target: str | None = None, outcome: str = "ok", detail: dict | None = None) -> dict:
        detail = detail or {}
        _check_detail(detail)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        with os.fdopen(fd, "r+b") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                seq, prev = self._last(fh)
                record = {
                    "seq": seq + 1,
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock())),
                    "actor": actor,
                    "action": action,
                    "target": target,
                    "outcome": outcome,
                    "detail": detail,
                    "prev": prev,
                }
                record["hash"] = chain_hash(prev, {k: v for k, v in record.items() if k != "hash"})
                fh.seek(0, os.SEEK_END)
                fh.write((json.dumps(record, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii"))
                fh.flush()
                os.fsync(fh.fileno())
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)
        return record

    def read(self) -> list[dict]:
        if not self.path.is_file():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def head(self) -> tuple[int, str]:
        records = self.read()
        return (records[-1]["seq"], records[-1]["hash"]) if records else (0, GENESIS)

    def verify(self, expected_head: tuple[int, str] | None = None) -> VerifyResult:
        prev = GENESIS
        count = 0
        if self.path.is_file():
            for lineno, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    return VerifyResult(False, count, lineno, "blank line inside the log")
                try:
                    rec = json.loads(line)
                    stored = rec.pop("hash")
                except (ValueError, KeyError):
                    return VerifyResult(False, count, lineno, "unreadable record")
                if rec.get("seq") != count + 1:
                    return VerifyResult(False, count, lineno, f"sequence gap: expected {count + 1}, found {rec.get('seq')}")
                if rec.get("prev") != prev:
                    return VerifyResult(False, count, lineno, "previous-hash link is broken")
                if chain_hash(prev, rec) != stored:
                    return VerifyResult(False, count, lineno, "record content does not match its hash")
                prev = stored
                count += 1
        if expected_head is not None and (count, prev) != (expected_head[0], expected_head[1]):
            return VerifyResult(False, count, None, "log head differs from the anchored head (truncated or replaced)")
        return VerifyResult(True, count)

    def write_anchor(self, anchor_path: Path) -> tuple[int, str]:
        seq, digest = self.head()
        Path(anchor_path).parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(anchor_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(f"{seq} {digest}\n")
        return seq, digest

    @staticmethod
    def read_anchor(anchor_path: Path) -> tuple[int, str] | None:
        try:
            seq, digest = Path(anchor_path).read_text(encoding="ascii").split()
            return int(seq), digest
        except (OSError, ValueError):
            return None
