"""Detections over REAL log files only. No sample events: no file, no findings."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

FAILED = re.compile(r"sshd(?:\[\d+\])?: Failed (?:password|publickey) for (?:invalid user )?(\S+) from (\d{1,3}(?:\.\d{1,3}){3}|[0-9a-fA-F:]+) port")
ACCEPTED = re.compile(r"sshd(?:\[\d+\])?: Accepted \S+ for (\S+) from (\S+) port")


def analyze_auth(path: Path, threshold: int = 5) -> dict:
    if not path.is_file():
        return {"error": f"{path} does not exist: nothing to analyse (no events are invented)"}
    failed: Counter[str] = Counter()
    users: dict[str, set[str]] = {}
    accepted_after_failures = []
    lines = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        lines += 1
        m = FAILED.search(line)
        if m:
            user, ip = m.groups()
            failed[ip] += 1
            users.setdefault(ip, set()).add(user)
            continue
        a = ACCEPTED.search(line)
        if a and failed[a.group(2)] >= threshold:
            accepted_after_failures.append({"user": a.group(1), "ip": a.group(2), "prior_failures": failed[a.group(2)]})
    alerts = [{"ip": ip, "failures": n, "users_tried": sorted(users[ip])} for ip, n in failed.most_common() if n >= threshold]
    return {"lines": lines, "brute_force_suspects": alerts, "success_after_many_failures": accepted_after_failures, "threshold": threshold}
