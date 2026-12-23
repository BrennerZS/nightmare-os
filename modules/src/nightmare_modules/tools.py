"""Heavy security/development tools, installed on demand from package tiers (never silently dropped)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from .common import Result, Runner, default_runner

TIER_NAME = re.compile(r"^[a-z0-9-]+$")
ON_DEMAND = ("security-heavy", "development-extended")


def read_tier(tier_dir: Path, tier: str) -> list[str]:
    if not TIER_NAME.match(tier):
        raise ValueError(f"invalid tier name: {tier!r}")
    path = tier_dir / f"{tier}.txt"
    if not path.is_file():
        raise FileNotFoundError(f"unknown tier {tier!r}; available: {', '.join(list_tiers(tier_dir))}")
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        name = line.split("#", 1)[0].strip()
        if name:
            out.append(name)
    return out


def list_tiers(tier_dir: Path) -> list[str]:
    return sorted(p.stem for p in tier_dir.glob("*.txt")) if tier_dir.is_dir() else []


def parse_size(text: str) -> int:
    m = re.match(r"([\d.,]+)\s*(B|KiB|MiB|GiB)", text.strip())
    if not m:
        return 0
    return int(float(m.group(1).replace(",", ".")) * {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}[m.group(2)])


def plan(tier_dir: Path, tier: str, run: Runner = default_runner) -> dict:
    """What `install` would do: missing packages, those unknown to the repositories, and download size."""
    names = read_tier(tier_dir, tier)
    missing_proc: Result = run(["pacman", "-T", *names])  # prints the names that are NOT installed
    missing = [n for n in missing_proc.stdout.split() if n]
    unknown, download = [], 0
    for name in missing:
        info = run(["pacman", "-Si", "--", name])
        if info.returncode != 0:
            unknown.append(name)
            continue
        m = re.search(r"Download Size\s*:\s*(.+)", info.stdout)
        download += parse_size(m.group(1)) if m else 0
    return {"tier": tier, "packages": names, "missing": [m for m in missing if m not in unknown], "unknown": unknown, "download_bytes": download}


def free_bytes(path: str = "/var/cache/pacman/pkg") -> int:
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(p).free


def install(tier_dir: Path, tier: str, *, confirm: str, run: Runner = default_runner, free: int | None = None) -> Result:
    """Install a tier. Needs the typed phrase `install <tier>` and refuses when disk space looks insufficient."""
    if confirm != f"install {tier}":
        return Result(2, "", f"confirmation must be exactly 'install {tier}'")
    p = plan(tier_dir, tier, run)
    if p["unknown"]:
        return Result(1, "", "not in the configured repositories: " + ", ".join(p["unknown"]))
    if not p["missing"]:
        return Result(0, "everything in this tier is already installed\n")
    available = free_bytes() if free is None else free
    if p["download_bytes"] * 3 > available:  # downloads plus unpacked size, conservative
        return Result(1, "", f"not enough free space: need about {p['download_bytes'] * 3} bytes, have {available}")
    return run(["pacman", "-S", "--needed", "--noconfirm", "--", *p["missing"]])
