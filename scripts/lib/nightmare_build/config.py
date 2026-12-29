"""Build configuration loading and validation."""

from __future__ import annotations

import configparser
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = REPO_ROOT / "config" / "nightmare.conf"

TIER_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
INSTALL_DIR_RE = re.compile(r"^[a-z0-9]{1,30}$")
LABEL_PREFIX_RE = re.compile(r"^[A-Z0-9_]{1,16}$")
VALID_BOOTMODES = ("bios.syslinux", "uefi.grub", "uefi.systemd-boot")
VALID_EDITIONS = ("dev", "production")
VALID_PRODUCTION_MODES = ("wizard", "individual")

# The 5 GB rule is the owner's (5 GB again since 2026-12-29, to fit Steam; 4 GB from 2026-12-27). Environment overrides may only tighten it.
PROJECT_MAX_BYTES = 5_000_000_000


class ConfigError(ValueError):
    """Raised for any invalid build configuration."""


@dataclass(frozen=True)
class BuildConfig:
    iso_name: str
    install_dir: str
    label_prefix: str
    max_bytes: int
    warn_ratio: float
    publisher: str
    application: str
    arch: str
    edition: str
    production_mode: str
    tiers: tuple[str, ...]
    bootmodes: tuple[str, ...]
    airootfs_image_type: str
    airootfs_image_tool_options: tuple[str, ...]
    min_free_gib: int
    blackarch_repo_name: str
    blackarch_repo_server: str
    blackarch_keyring_package: str
    blackarch_signers_file: str
    compression_ratio: float


def _split(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _normalise_tiers(tiers: tuple[str, ...]) -> tuple[str, ...]:
    out: list[str] = []
    for tier in ("base", *tiers):
        if not TIER_RE.match(tier):
            raise ConfigError(f"invalid tier name: {tier!r}")
        if tier not in out:
            out.append(tier)
    return tuple(out)


def load_config(path: Path | None = None, env: Mapping[str, str] | None = None) -> BuildConfig:
    """Load config/nightmare.conf and apply NM_* environment overrides."""
    env = os.environ if env is None else env
    path = Path(path) if path else DEFAULT_CONFIG
    parser = configparser.ConfigParser(interpolation=None)
    if not parser.read(path, encoding="utf-8"):
        raise ConfigError(f"cannot read config file: {path}")

    def get(section: str, key: str) -> str:
        try:
            return parser.get(section, key).strip()
        except (configparser.NoSectionError, configparser.NoOptionError) as exc:
            raise ConfigError(f"missing [{section}] {key} in {path}") from exc

    try:
        max_bytes = int(get("iso", "max_bytes"))
        warn_ratio = float(get("iso", "warn_ratio"))
        min_free = int(get("build", "min_free_gib"))
        ratio = float(get("estimate", "compression_ratio"))
    except ValueError as exc:
        raise ConfigError(f"numeric value expected: {exc}") from exc

    if max_bytes != PROJECT_MAX_BYTES:
        raise ConfigError(
            f"[iso] max_bytes must equal the project limit {PROJECT_MAX_BYTES}; got {max_bytes}"
        )
    override = env.get("NM_MAX_BYTES")
    if override:
        try:
            wanted = int(override)
        except ValueError as exc:
            raise ConfigError(f"NM_MAX_BYTES must be an integer, got {override!r}") from exc
        if wanted <= 0:
            raise ConfigError("NM_MAX_BYTES must be positive")
        if wanted > max_bytes:
            raise ConfigError(
                f"NM_MAX_BYTES={wanted} would RAISE the project limit {max_bytes}; refused"
            )
        max_bytes = wanted

    if not 0.5 <= warn_ratio < 1.0:
        raise ConfigError("[iso] warn_ratio must be in [0.5, 1.0)")
    if not 0.1 <= ratio <= 1.0:
        raise ConfigError("[estimate] compression_ratio must be in [0.1, 1.0]")

    edition = env.get("NM_EDITION") or get("build", "default_edition")
    if edition not in VALID_EDITIONS:
        raise ConfigError(f"edition must be one of {VALID_EDITIONS}, got {edition!r}")
    prod_mode = env.get("NM_PRODUCTION_MODE") or get("build", "default_production_mode")
    if prod_mode not in VALID_PRODUCTION_MODES:
        raise ConfigError(f"production mode must be one of {VALID_PRODUCTION_MODES}")

    tiers = _normalise_tiers(_split(env.get("NM_TIERS") or get("build", "default_tiers")))

    bootmodes = _split(get("build", "bootmodes"))
    if not bootmodes or any(m not in VALID_BOOTMODES for m in bootmodes):
        raise ConfigError(f"bootmodes must be a subset of {VALID_BOOTMODES}")
    if "uefi.grub" in bootmodes and "uefi.systemd-boot" in bootmodes:
        raise ConfigError("uefi.grub and uefi.systemd-boot cannot be combined (archiso >= 89)")

    install_dir = get("iso", "install_dir")
    if not INSTALL_DIR_RE.match(install_dir):
        raise ConfigError("[iso] install_dir must match [a-z0-9]{1,30}")
    label_prefix = get("iso", "label_prefix")
    if not LABEL_PREFIX_RE.match(label_prefix):
        raise ConfigError("[iso] label_prefix must match [A-Z0-9_]{1,16}")

    return BuildConfig(
        iso_name=get("iso", "name"),
        install_dir=install_dir,
        label_prefix=label_prefix,
        max_bytes=max_bytes,
        warn_ratio=warn_ratio,
        publisher=get("iso", "publisher"),
        application=get("iso", "application"),
        arch=get("build", "arch"),
        edition=edition,
        production_mode=prod_mode,
        tiers=tiers,
        bootmodes=bootmodes,
        airootfs_image_type=get("build", "airootfs_image_type"),
        airootfs_image_tool_options=_split(get("build", "airootfs_image_tool_options")),
        min_free_gib=min_free,
        blackarch_repo_name=get("blackarch", "repo_name"),
        blackarch_repo_server=get("blackarch", "repo_server"),
        blackarch_keyring_package=get("blackarch", "keyring_package"),
        blackarch_signers_file=get("blackarch", "signers_file"),
        compression_ratio=ratio,
    )
