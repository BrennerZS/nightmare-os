"""ISO size gate: the build must FAIL when the image exceeds the hard limit."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

EXIT_OK = 0
EXIT_TOO_BIG = 3
EXIT_MISSING = 4
EXIT_INVALID = 5


def format_bytes(value: int) -> str:
    """Human readable size with exact bytes, e.g. '4.66 GiB (5000000000 bytes)'."""
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    size = float(abs(value))
    unit = 0
    while size >= 1024 and unit < len(units) - 1:
        size /= 1024
        unit += 1
    sign = "-" if value < 0 else ""
    return f"{sign}{size:.2f} {units[unit]} ({value} bytes)"


@dataclass(frozen=True)
class SizeResult:
    path: str
    size: int | None
    limit: int
    status: str  # ok | too_big | missing | invalid
    warn_ratio: float = 0.92

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    @property
    def margin(self) -> int | None:
        return None if self.size is None else self.limit - self.size

    @property
    def ratio(self) -> float | None:
        return None if self.size is None else self.size / self.limit

    @property
    def near_limit(self) -> bool:
        return self.ok and self.ratio is not None and self.ratio >= self.warn_ratio

    def exit_code(self) -> int:
        return {
            "ok": EXIT_OK,
            "too_big": EXIT_TOO_BIG,
            "missing": EXIT_MISSING,
            "invalid": EXIT_INVALID,
        }[self.status]

    def message(self) -> str:
        if self.status == "missing":
            return f"FAIL: ISO not found: {self.path}"
        if self.status == "invalid":
            return f"FAIL: not a usable ISO file (empty or not a regular file): {self.path}"
        assert self.size is not None and self.margin is not None
        if self.status == "too_big":
            return (
                f"FAIL: ISO is {format_bytes(self.size)}, limit is {format_bytes(self.limit)}; "
                f"over by {format_bytes(-self.margin)}. Nothing was removed automatically. "
                f"See the package size report and move tools to an on-demand tier."
            )
        line = f"OK: ISO is {format_bytes(self.size)}; limit {format_bytes(self.limit)}; margin {format_bytes(self.margin)}"
        if self.near_limit:
            line += f"  [WARNING: above {self.warn_ratio:.0%} of the limit]"
        return line


def check_iso_size(path: str | os.PathLike[str], limit: int, warn_ratio: float = 0.92) -> SizeResult:
    """Return the verdict for an ISO file. The limit is inclusive (size <= limit passes)."""
    if limit <= 0:
        raise ValueError("limit must be positive")
    p = Path(path)
    try:
        st = p.stat()
    except FileNotFoundError:
        return SizeResult(str(p), None, limit, "missing", warn_ratio)
    if not p.is_file() or st.st_size <= 0:
        return SizeResult(str(p), st.st_size, limit, "invalid", warn_ratio)
    status = "ok" if st.st_size <= limit else "too_big"
    return SizeResult(str(p), st.st_size, limit, status, warn_ratio)


def estimate_compressed(installed_bytes: int, ratio: float) -> int:
    """Pre-build ESTIMATE of the compressed payload. Never used as the gate."""
    if installed_bytes < 0:
        raise ValueError("installed_bytes must be >= 0")
    if not 0 < ratio <= 1:
        raise ValueError("ratio must be in (0, 1]")
    return int(installed_bytes * ratio)
