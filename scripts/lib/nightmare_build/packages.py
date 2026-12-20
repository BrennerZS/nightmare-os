"""Package tiers, composition of packages.x86_64 and manifest consistency checks."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

PKG_RE = re.compile(r"^[a-z0-9@_+][a-z0-9@._+-]*$")
VALID_ORIGINS = ("arch", "blackarch", "aur", "none")
VALID_MEMBERSHIP = ("primary-source", "indirect", "unverified")
REQUIRED_MANIFEST_FIELDS = ("package", "tier", "origin", "category", "docs", "evidence", "membership")


class PackageListError(ValueError):
    """Invalid package list, tier selection or manifest."""


def parse_package_file(path: str | Path) -> list[str]:
    """Read one package per line. '#' starts a comment (whole line or trailing)."""
    names: list[str] = []
    seen: set[str] = set()
    for lineno, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if not PKG_RE.match(line):
            raise PackageListError(f"{path}:{lineno}: invalid package name {line!r}")
        if line in seen:
            raise PackageListError(f"{path}:{lineno}: duplicate package {line!r}")
        seen.add(line)
        names.append(line)
    return names


def load_patterns(path: str | Path) -> list[re.Pattern[str]]:
    """Load one regular expression per line (comments allowed)."""
    patterns: list[re.Pattern[str]] = []
    for lineno, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        try:
            patterns.append(re.compile(line, re.IGNORECASE))
        except re.error as exc:
            raise PackageListError(f"{path}:{lineno}: bad regex {line!r}: {exc}") from exc
    return patterns


def available_tiers(tiers_dir: str | Path) -> dict[str, Path]:
    return {p.stem: p for p in sorted(Path(tiers_dir).glob("*.txt"))}


@dataclass(frozen=True)
class Composition:
    tiers: tuple[str, ...]
    by_tier: dict[str, list[str]]
    packages: list[str]

    def render(self, header: str = "") -> str:
        """packages.x86_64 content. Only whole-line comments, as archiso documents."""
        lines = [f"# {text}" for text in header.splitlines() if text.strip()]
        for tier in self.tiers:
            lines.append("")
            lines.append(f"# ---- tier: {tier} ({len(self.by_tier[tier])} packages) ----")
            lines.extend(self.by_tier[tier])
        lines.append("")
        return "\n".join(lines)


def compose(
    tiers_dir: str | Path,
    selected: Sequence[str],
    *,
    mandatory: Iterable[str] = (),
    forbidden: Iterable[re.Pattern[str]] = (),
) -> Composition:
    """Assemble the final package list for the selected tiers, or raise PackageListError."""
    files = available_tiers(tiers_dir)
    order: list[str] = []
    for tier in ("base", *selected):
        if tier not in order:
            order.append(tier)
    missing = [t for t in order if t not in files]
    if missing:
        raise PackageListError(f"unknown tier(s): {', '.join(missing)} (available: {', '.join(files)})")

    by_tier: dict[str, list[str]] = {}
    owner: dict[str, str] = {}
    packages: list[str] = []
    for tier in order:
        by_tier[tier] = parse_package_file(files[tier])
        for name in by_tier[tier]:
            if name in owner:
                raise PackageListError(f"package {name!r} listed in both tier {owner[name]!r} and {tier!r}")
            owner[name] = tier
            packages.append(name)

    absent = [name for name in mandatory if name not in owner]
    if absent:
        raise PackageListError(f"mandatory package(s) missing from selected tiers: {', '.join(absent)}")
    patterns = list(forbidden)
    hits = sorted({name for name in packages for pat in patterns if pat.search(name)})
    if hits:
        raise PackageListError(f"forbidden package(s) selected (AI runtimes are out of scope for v1): {', '.join(hits)}")
    return Composition(tuple(order), by_tier, packages)


def load_manifest(path: str | Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not isinstance(data.get("tools"), list):
        raise PackageListError("manifest must have schema=1 and a 'tools' list")
    return data["tools"]


def check_repository(root: str | Path) -> list[str]:
    """Static consistency checks over packages/. Returns a list of error strings."""
    root = Path(root)
    pk = root / "packages"
    errors: list[str] = []
    try:
        files = available_tiers(pk / "tiers")
        if "base" not in files:
            errors.append("packages/tiers/base.txt is missing")
        tier_pkgs: dict[str, list[str]] = {}
        for name, file in files.items():
            tier_pkgs[name] = parse_package_file(file)
    except PackageListError as exc:
        return [str(exc)]

    owner: dict[str, str] = {}
    for tier, names in tier_pkgs.items():
        for name in names:
            if name in owner:
                errors.append(f"{name!r} appears in tiers {owner[name]!r} and {tier!r}")
            owner[name] = tier

    try:
        mandatory = parse_package_file(pk / "mandatory.txt")
        for name in mandatory:
            if owner.get(name) != "base":
                errors.append(f"mandatory package {name!r} must be in tier 'base'")
        patterns = load_patterns(pk / "forbidden-ai.txt")
        for name, tier in owner.items():
            if any(p.search(name) for p in patterns):
                errors.append(f"forbidden AI-runtime package {name!r} in tier {tier!r}")
    except (PackageListError, FileNotFoundError) as exc:
        errors.append(str(exc))

    try:
        tools = load_manifest(pk / "manifest.json")
    except (PackageListError, FileNotFoundError, json.JSONDecodeError) as exc:
        errors.append(f"manifest: {exc}")
        return errors

    listed: set[str] = set()
    for i, tool in enumerate(tools):
        label = tool.get("package", f"#{i}")
        for field in REQUIRED_MANIFEST_FIELDS:
            if not tool.get(field):
                errors.append(f"manifest {label}: missing field {field!r}")
        if tool.get("origin") not in VALID_ORIGINS:
            errors.append(f"manifest {label}: origin must be one of {VALID_ORIGINS}")
        if tool.get("membership") not in VALID_MEMBERSHIP:
            errors.append(f"manifest {label}: membership must be one of {VALID_MEMBERSHIP}")
        pkg = tool.get("package")
        if pkg in listed:
            errors.append(f"manifest: duplicate entry for {pkg!r}")
        listed.add(pkg)
        if pkg in owner and owner[pkg] != tool.get("tier"):
            errors.append(f"manifest {pkg}: tier {tool.get('tier')!r} but listed in tier file {owner[pkg]!r}")
        if pkg not in owner:
            errors.append(f"manifest {pkg}: not present in any tier file")
    for tier, names in tier_pkgs.items():
        if tier == "base":
            continue
        for name in names:
            if name not in listed:
                errors.append(f"tier {tier}: {name!r} has no manifest entry (origin/docs/evidence required)")
    return errors
