"""Background jobs with a live log, so the graphical store can show what an install or download is doing."""

from __future__ import annotations

import os
import secrets
import subprocess
import threading
from typing import Callable

MAX_LINES = 4000


class Job:
    def __init__(self, title: str) -> None:
        self.id = secrets.token_hex(6)
        self.title = title
        self.lines: list[str] = []
        self.done = False
        self.code: int | None = None
        self._lock = threading.Lock()

    def emit(self, line: str) -> None:
        with self._lock:
            if len(self.lines) < MAX_LINES:
                self.lines.append(line.rstrip("\n")[:500])

    def view(self, since: int = 0) -> dict:
        with self._lock:
            return {"id": self.id, "title": self.title, "lines": self.lines[since:], "next": len(self.lines), "done": self.done, "code": self.code}


class JobManager:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def start(self, title: str, fn: Callable[[Callable[[str], None]], int], sync: bool = False) -> Job:
        job = Job(title)
        with self._lock:
            if len(self.jobs) > 50:
                for k in [k for k, j in self.jobs.items() if j.done][:25]:
                    self.jobs.pop(k, None)
            self.jobs[job.id] = job

        def run() -> None:
            try:
                job.code = fn(job.emit)
            except Exception as exc:  # noqa: BLE001 - shown to the person, never swallowed silently
                job.emit(f"erro: {exc}")
                job.code = 1
            job.done = True

        if sync:
            run()
        else:
            threading.Thread(target=run, daemon=True).start()
        return job

    def get(self, jid: str) -> Job | None:
        return self.jobs.get(jid)


def run_process(argv: list[str], emit: Callable[[str], None], env_extra: dict[str, str] | None = None) -> int:
    emit("$ " + " ".join(argv))
    env = dict(os.environ, **(env_extra or {}))
    try:
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, env=env)  # noqa: S603
    except OSError as exc:
        emit(f"nao foi possivel executar {argv[0]}: {exc}")
        return 127
    assert p.stdout is not None
    for line in p.stdout:
        emit(line)
    return p.wait()
