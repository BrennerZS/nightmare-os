"""Offline evidence from a local clone of the BlackArch PKGBUILD repository.

The package manifest records, for every optional tool, where it comes from and what the
claim rests on. This module reads a clone of https://github.com/BlackArch/blackarch (never
modified, never imported as code) and answers two questions:

* does BlackArch carry its own PKGBUILD for the package (``primary-source``)?
* is the package a dependency of the ``blackarch-officials`` meta package, whose description
  says it installs official security tools from the Arch Linux repository (``indirect``
  evidence that the Arch repositories carry it)?

``check_manifest`` turns those answers into a drift check, so a manifest claim that stops
being true after a BlackArch update is reported instead of silently kept.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

OFFICIALS_PACKAGE = "blackarch-officials"


@dataclass(frozen=True)
class BlackArchInfo:
    name: str
    pkgver: str | None
    licenses: tuple[str, ...]
    url: str | None
    groups: tuple[str, ...]


def _scalar(text: str, key: str) -> str | None:
    match = re.search(rf"""^{key}=(?:'([^']*)'|"([^"]*)"|(\S+))""", text, re.M)
    if not match:
        return None
    return next(group for group in match.groups() if group is not None)


def _items(block: str) -> tuple[str, ...]:
    return tuple(a or b or c for a, b, c in re.findall(r"""'([^']*)'|"([^"]*)"|([^\s'"()]+)""", block))


def _array(text: str, key: str) -> tuple[str, ...]:
    match = re.search(rf"^\s*{key}=\(([^)]*)\)", text, re.M | re.S)
    return _items(match.group(1)) if match else ()


def blackarch_package_dir(clone: str | Path) -> Path:
    return Path(clone) / "packages"


def read_pkgbuild(clone: str | Path, name: str) -> BlackArchInfo | None:
    """Parse the simple metadata fields of packages/<name>/PKGBUILD, or None if absent."""
    path = blackarch_package_dir(clone) / name / "PKGBUILD"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    return BlackArchInfo(
        name=name,
        pkgver=_scalar(text, "pkgver"),
        licenses=_array(text, "license"),
        url=_scalar(text, "url"),
        groups=_array(text, "groups"),
    )


def officials_depends(clone: str | Path) -> set[str]:
    """Dependencies of blackarch-officials for x86_64 (the first depends=( ... ) block)."""
    path = blackarch_package_dir(clone) / OFFICIALS_PACKAGE / "PKGBUILD"
    if not path.is_file():
        raise FileNotFoundError(f"{OFFICIALS_PACKAGE} PKGBUILD not found under {clone}")
    text = path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"depends=\(([^)]*)\)", text, re.S)
    if not match:
        raise ValueError(f"no depends=( ... ) block in {path}")
    return {item for item in _items(match.group(1)) if item}


def clone_revision(clone: str | Path) -> tuple[str, str] | None:
    """(commit, commit date) of the clone, or None when git or the history is unavailable."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(clone), "log", "-1", "--format=%H %cs"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    parts = proc.stdout.split()
    return (parts[0], parts[1]) if proc.returncode == 0 and len(parts) == 2 else None


def observe(clone: str | Path, names: list[str]) -> dict[str, dict]:
    """What the clone says about each package name."""
    officials = officials_depends(clone)
    seen: dict[str, dict] = {}
    for name in names:
        info = read_pkgbuild(clone, name)
        seen[name] = {
            "blackarch_pkgbuild": info,
            "officials_dependency": name in officials,
        }
    return seen


def check_manifest(tools: list[dict], clone: str | Path) -> tuple[list[str], list[str]]:
    """Compare manifest claims with the clone. Returns (errors, upgrade_hints)."""
    observed = observe(clone, [t["package"] for t in tools])
    errors: list[str] = []
    hints: list[str] = []
    for tool in tools:
        name = tool["package"]
        seen = observed[name]
        membership = tool.get("membership")
        has_pkgbuild = seen["blackarch_pkgbuild"] is not None
        in_officials = seen["officials_dependency"]
        if membership == "primary-source" and not has_pkgbuild:
            errors.append(f"{name}: manifest says primary-source but the clone has no PKGBUILD for it")
        if membership == "indirect" and not in_officials:
            errors.append(f"{name}: manifest says indirect but it is no longer a dependency of {OFFICIALS_PACKAGE}")
        if tool.get("origin") == "blackarch" and not has_pkgbuild:
            errors.append(f"{name}: origin is blackarch but the clone has no PKGBUILD for it")
        if membership == "unverified" and (has_pkgbuild or in_officials):
            hints.append(f"{name}: evidence now exists in the clone; membership can be upgraded")
    return errors, hints
