"""File locations, relative to a configurable root (``/`` on a real system)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Paths:
    root: Path = Path("/")

    def at(self, absolute: str) -> Path:
        return self.root / absolute.lstrip("/")

    @property
    def nightmare_etc(self) -> Path:
        return self.at("/etc/nightmare")

    @property
    def policy_file(self) -> Path:
        return self.at("/etc/nightmare/policy.json")

    @property
    def mfa_dir(self) -> Path:
        return self.at("/etc/nightmare/mfa")

    @property
    def u2f_mappings(self) -> Path:
        return self.at("/etc/nightmare/u2f_mappings")

    @property
    def state_dir(self) -> Path:
        return self.at("/var/lib/nightmare")

    @property
    def audit_log(self) -> Path:
        return self.at("/var/log/nightmare/audit.jsonl")

    @property
    def audit_anchor(self) -> Path:
        return self.at("/var/log/nightmare/audit.anchor")

    @property
    def run_dir(self) -> Path:
        return self.at("/run/nightmare")

    @property
    def issue_file(self) -> Path:
        return self.at("/run/nightmare/issue")

    @property
    def sessions_dir(self) -> Path:
        return self.at("/run/nightmare/sessions")

    @property
    def build_info(self) -> Path:
        return self.at("/usr/share/nightmare/build-info.json")

    @property
    def first_access(self) -> Path:
        return self.at("/usr/share/nightmare/first-access.json")

    @property
    def passwd(self) -> Path:
        return self.at("/etc/passwd")

    @property
    def shadow(self) -> Path:
        return self.at("/etc/shadow")

    @property
    def group(self) -> Path:
        return self.at("/etc/group")

    @property
    def cmdline(self) -> Path:
        return self.at("/proc/cmdline")
