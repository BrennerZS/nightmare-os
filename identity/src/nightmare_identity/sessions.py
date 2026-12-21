"""Short-lived elevated sessions for the Owner Console (stored in /run, gone at reboot)."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .paths import Paths
from .policy import SessionPolicy


@dataclass
class Session:
    uid: int
    user: str
    started: float
    last: float
    mfa_at: float | None


class Sessions:
    def __init__(self, paths: Paths, policy: SessionPolicy, mfa_recent_seconds: int, clock: Callable[[], float] = time.time) -> None:
        self.dir = paths.sessions_dir
        self.policy = policy
        self.mfa_recent = mfa_recent_seconds
        self.clock = clock

    def _file(self, uid: int) -> Path:
        return self.dir / f"{int(uid)}.json"

    def _write(self, s: Session) -> None:
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.dir, 0o700)
        tmp = self._file(s.uid).with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"uid": s.uid, "user": s.user, "started": s.started, "last": s.last, "mfa_at": s.mfa_at}, fh)
        os.replace(tmp, self._file(s.uid))

    def get(self, uid: int) -> Session | None:
        """The live session, or None. Expired sessions are removed on the spot."""
        try:
            data = json.loads(self._file(uid).read_text(encoding="utf-8"))
            s = Session(int(data["uid"]), str(data["user"]), float(data["started"]), float(data["last"]), data.get("mfa_at"))
        except (OSError, ValueError, KeyError):
            return None
        now = self.clock()
        if now - s.started > self.policy.elevated_ttl_seconds or now - s.last > self.policy.idle_timeout_seconds:
            self.close(uid)
            return None
        return s

    def open(self, uid: int, user: str) -> Session:
        now = self.clock()
        s = Session(uid, user, now, now, None)
        self._write(s)
        return s

    def touch(self, uid: int) -> Session | None:
        s = self.get(uid)
        if s:
            s.last = self.clock()
            self._write(s)
        return s

    def mark_mfa(self, uid: int, user: str) -> Session:
        s = self.get(uid) or self.open(uid, user)
        s.mfa_at = s.last = self.clock()
        self._write(s)
        return s

    def mfa_recent_ok(self, uid: int) -> bool:
        s = self.get(uid)
        return bool(s and s.mfa_at is not None and self.clock() - s.mfa_at <= self.mfa_recent)

    def close(self, uid: int) -> None:
        try:
            self._file(uid).unlink()
        except FileNotFoundError:
            pass
