from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PROFILES = ("low-resource", "standard", "high-performance")
MAX_IMPORT_BYTES = 50 * 1024 * 1024
MAGIC = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg", b"RIFF": "webp"}


@dataclass(frozen=True)
class Effects:
    animated: bool
    parallax: bool
    particles: int
    rain: bool
    transition_ms: int


def effective_effects(profile: str, intensity: int, reduced_motion: bool) -> Effects:
    """Effects actually enabled. Reduced motion and the low-resource profile always fall back to a static image."""
    if profile not in PROFILES:
        raise ValueError(f"profile must be one of {PROFILES}")
    if not 0 <= intensity <= 3:
        raise ValueError("intensity must be 0 to 3")
    if reduced_motion or profile == "low-resource" or intensity == 0:
        return Effects(False, False, 0, False, 0)
    scale = {"standard": 1, "high-performance": 2}[profile]
    return Effects(True, intensity >= 2, 20 * intensity * scale, intensity >= 2 and profile == "high-performance", 150 * intensity)


def check_import(path: Path) -> str:
    """Validate a user-imported wallpaper by content, not by extension. Returns the image kind."""
    if not path.is_file():
        raise FileNotFoundError(path)
    if path.stat().st_size > MAX_IMPORT_BYTES:
        raise ValueError("image larger than 50 MiB")
    head = path.read_bytes()[:12]
    for magic, kind in MAGIC.items():
        if head.startswith(magic) and (kind != "webp" or head[8:12] == b"WEBP"):
            return kind
    raise ValueError("not a PNG, JPEG or WebP image")
