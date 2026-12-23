from __future__ import annotations

import shutil
from collections.abc import Callable

# profile -> list of (command, arch package that provides it)
PROFILES = {
    "python": [("python3", "python"), ("pip", "python-pip"), ("git", "git")],
    "node": [("node", "nodejs"), ("npm", "npm"), ("git", "git")],
    "rust": [("rustc", "rust"), ("cargo", "rust"), ("git", "git")],
    "c-cpp": [("gcc", "gcc"), ("make", "make"), ("cmake", "cmake"), ("gdb", "gdb")],
    "containers": [("podman", "podman")],
}


def check(profile: str, which: Callable[[str], str | None] = shutil.which) -> dict:
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}; available: {', '.join(PROFILES)}")
    present, missing = [], []
    for cmd, pkg in PROFILES[profile]:
        (present if which(cmd) else missing).append((cmd, pkg))
    return {"profile": profile, "present": [c for c, _ in present], "missing": [c for c, _ in missing], "install_packages": sorted({p for _, p in missing})}
