"""Read-only evidence handling: acquisition copies with hashes and a hash-chained custody log."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Custody:
    def __init__(self, base: Path):
        self.base = base
        self.log = base / "custody.jsonl"

    def records(self) -> list[dict]:
        if not self.log.is_file():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines() if line]

    def append(self, actor: str, action: str, item: str, detail: dict, now: datetime | None = None) -> dict:
        prev = self.records()
        prev_hash = prev[-1]["hash"] if prev else GENESIS
        rec = {"seq": len(prev) + 1, "ts": (now or datetime.now(timezone.utc)).isoformat(), "actor": actor, "action": action, "item": item, "detail": detail, "prev": prev_hash}
        rec["hash"] = hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()
        self.base.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o640)
        with os.fdopen(fd, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
        return rec

    def verify(self) -> tuple[bool, str]:
        prev = GENESIS
        for rec in self.records():
            body = {k: v for k, v in rec.items() if k != "hash"}
            if rec["prev"] != prev or hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() != rec["hash"]:
                return False, f"chain broken at record {rec['seq']}"
            prev = rec["hash"]
        return True, f"{len(self.records())} records, chain ok"


def acquire(base: Path, source: Path, actor: str, case: str) -> Path:
    """Copy `source` into the evidence store read-only, record both hashes. The source is never modified."""
    if not source.is_file():
        raise FileNotFoundError(source)
    dest = base / "evidence" / case / source.name
    if dest.exists():
        raise FileExistsError(f"{dest} already exists: evidence is never overwritten")
    dest.parent.mkdir(parents=True, exist_ok=True)
    before = sha256_file(source)
    shutil.copyfile(source, dest)
    dest.chmod(0o440)
    after = sha256_file(dest)
    if before != after:
        dest.unlink()
        raise OSError("copy hash differs from the source hash; acquisition aborted")
    Custody(base).append(actor, "acquire", str(dest.relative_to(base)), {"sha256": after, "bytes": dest.stat().st_size, "source": str(source)})
    return dest


def verify_item(base: Path, item: str) -> bool:
    """Re-hash an item and compare with its last recorded hash."""
    recorded = [r for r in Custody(base).records() if r["item"] == item and "sha256" in r["detail"]]
    return bool(recorded) and sha256_file(base / item) == recorded[-1]["detail"]["sha256"]
