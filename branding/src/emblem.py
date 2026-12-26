"""The NIGHTMARE OS emblem: derived layers built from branding/src/assets/emblem-source.png.

The source is the project owner's artwork (guardian helmet, silver star and halo, red ring, red eyes,
on near-black). Everything here is deterministic and uses Pillow and numpy only.

Layers (all square RGBA, same canvas, so they stack exactly):
    base   the emblem keyed out of its black background, eyes dimmed so they can be lit separately
    halo   red bloom of the ring, meant to be faded over the base to make the ring pulse
    eyes   the lit eyes with their bloom, meant to be faded over the base to make them flicker
    full   base plus eyes at full brightness: the still logo for GRUB, wallpaper and login
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "assets" / "emblem-source.png"
WHITE_CAP = 245.0  # palette white is #F5F5F5: the keyed emblem never gets brighter than that
WORK = 1024  # derived layers are computed at this size, then reduced

# Eye boxes in source pixels (508 x 508): left eye, right eye.
EYE_BOXES = ((184, 244, 246, 290), (262, 244, 326, 290))
RING_BOX = (70, 70, 450, 205)  # x0, y0, x1, y1 around the halo ring in source pixels


def _family(a: np.ndarray, lock: bool = False) -> np.ndarray:
    """Pull every pixel into the project hues. Blue tint goes neutral and pink goes red (hue stays at 349
    degrees or warmer). With lock=True, strong reds are also set to the palette red #E32636 (never brighter)."""
    a = a.copy()
    r, g = a[..., 0], a[..., 1]
    a[..., 1] = np.minimum(g, r + 6.0)
    g = a[..., 1]
    a[..., 2] = np.minimum(a[..., 2], np.floor(g + 0.18 * np.maximum(r - g, 0)))
    if lock:
        redness = r - np.maximum(a[..., 1], a[..., 2])
        w = np.clip((redness - 90.0) / 80.0, 0, 1)
        rc = np.full_like(r, 227.0)  # alpha carries the brightness, so the colour of a red pixel is the palette red
        a[..., 0] = r * (1 - w) + rc * w
        a[..., 1] = a[..., 1] * (1 - w) + rc * (38.0 / 227.0) * w
        a[..., 2] = np.minimum(a[..., 2] * (1 - w) + rc * (54.0 / 227.0) * w, np.floor(a[..., 1] + 0.18 * np.maximum(a[..., 0] - a[..., 1], 0)))
    return a


def finish_rgb(img: Image.Image) -> Image.Image:
    """Final hue clamp for a flattened picture (rounding in the compositing can leave a pink pixel)."""
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    return Image.fromarray(np.clip(_family(a) + 0.0, 0, 255).astype(np.uint8), "RGB")


def _source_rgb(size: int) -> np.ndarray:
    img = Image.open(SOURCE).convert("RGB").resize((size, size), Image.LANCZOS)
    img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
    a = np.asarray(img).astype(np.float32)
    # Keep hues in the project family: red, orange and neutral. Blue tints in the silver go neutral.
    return _family(a)


def _key(rgb: np.ndarray) -> np.ndarray:
    """Black-to-alpha: alpha is the brightest channel, colour is divided by it, so the result over
    black is the original picture and over anything else it glows through."""
    mx = rgb.max(axis=2)
    alpha = np.clip(mx / WHITE_CAP, 0.0, 1.0)
    safe = np.maximum(alpha, 1e-4)[..., None]
    col = _family(np.clip(rgb / safe, 0, WHITE_CAP), lock=True)
    out = np.zeros(rgb.shape[:2] + (4,), np.float32)
    out[..., :3] = col
    out[..., 3] = alpha * 255.0
    return out


def _to_img(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGBA")


def _box_mask(size: int, boxes: tuple[tuple[int, int, int, int], ...], feather: float) -> np.ndarray:
    k = size / 508.0
    m = Image.new("L", (size, size), 0)
    px = m.load()
    for x0, y0, x1, y1 in boxes:
        for y in range(int(y0 * k), int(y1 * k)):
            for x in range(int(x0 * k), int(x1 * k)):
                px[x, y] = 255
    m = m.filter(ImageFilter.GaussianBlur(feather * k))
    return np.asarray(m).astype(np.float32) / 255.0


@lru_cache(maxsize=None)
def _work_layers() -> dict[str, np.ndarray]:
    rgb = _source_rgb(WORK)
    full = _key(rgb)

    eye_mask = _box_mask(WORK, EYE_BOXES, 3.0)
    # Only the bright, red-or-white eye pixels belong to the eyes: take brightness as a second gate.
    bright = np.clip((rgb.max(axis=2) - 60.0) / 120.0, 0, 1)
    eye_gate = eye_mask * bright
    dim = 1.0 - 0.92 * eye_gate  # the base keeps a faint ember where the eyes are
    base_rgb = rgb * dim[..., None]
    base = _key(base_rgb)

    # Eyes layer: original eye pixels plus a red bloom, keyed.
    eyes_rgb = rgb * eye_gate[..., None]
    bloom_src = Image.fromarray(np.clip(eyes_rgb, 0, 255).astype(np.uint8), "RGB")
    bloom = np.asarray(bloom_src.filter(ImageFilter.GaussianBlur(WORK / 508 * 7))).astype(np.float32)
    bloom_big = np.asarray(bloom_src.filter(ImageFilter.GaussianBlur(WORK / 508 * 18))).astype(np.float32)
    glow = np.zeros_like(eyes_rgb)
    glow[..., 0] = np.clip(bloom[..., 0] * 1.5 + bloom_big[..., 0] * 1.6, 0, 255)
    glow[..., 1] = np.clip(bloom[..., 1] * 0.25 + bloom_big[..., 1] * 0.15, 0, 255)
    glow[..., 2] = np.clip(bloom[..., 2] * 0.25 + bloom_big[..., 2] * 0.15, 0, 255)
    eyes = _key(np.maximum(eyes_rgb, glow))

    # Halo layer: red-dominant pixels of the ring, blurred into a bloom.
    k = WORK / 508.0
    x0, y0, x1, y1 = (int(v * k) for v in RING_BOX)
    redness = np.clip((rgb[..., 0] - np.maximum(rgb[..., 1], rgb[..., 2])) / 140.0, 0, 1)
    ring = np.zeros((WORK, WORK), np.float32)
    ring[y0:y1, x0:x1] = redness[y0:y1, x0:x1]
    ring *= np.clip(rgb.max(axis=2) / 140.0, 0, 1)
    # Keep only the elliptical band of the ring so the red edge of the star does not glow.
    yy, xx = np.mgrid[0:WORK, 0:WORK].astype(np.float32)
    d = np.sqrt(((xx / k - 258.0) / 160.0) ** 2 + ((yy / k - 137.0) / 50.0) ** 2)
    ring *= np.clip((d - 0.80) / 0.08, 0, 1) * np.clip((1.22 - d) / 0.08, 0, 1)
    ring_img = Image.fromarray((ring * 255).astype(np.uint8), "L")
    soft = np.asarray(ring_img.filter(ImageFilter.GaussianBlur(k * 5))).astype(np.float32) / 255.0
    wide = np.asarray(ring_img.filter(ImageFilter.GaussianBlur(k * 16))).astype(np.float32) / 255.0
    strength = np.clip(soft * 1.4 + wide * 1.1, 0, 1)
    halo_rgb = np.zeros((WORK, WORK, 3), np.float32)
    halo_rgb[..., 0] = strength * 235.0
    halo_rgb[..., 1] = strength * 18.0
    halo_rgb[..., 2] = strength * 30.0
    halo = _key(halo_rgb)
    return {"full": full, "base": base, "eyes": eyes, "halo": halo}


def layer(name: str, size: int) -> Image.Image:
    """One layer at `size` x `size` pixels. name: full, base, eyes or halo."""
    img = _to_img(_work_layers()[name])
    if size != WORK:
        # Premultiply before resizing so dark fringes do not leak into the edges.
        a = np.asarray(img).astype(np.float32)
        a[..., :3] *= a[..., 3:4] / 255.0
        pm = Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), "RGBA").resize((size, size), Image.LANCZOS)
        b = np.asarray(pm).astype(np.float32)
        al = np.maximum(b[..., 3:4], 1.0)
        b[..., :3] = _family(np.clip(b[..., :3] * 255.0 / al, 0, WHITE_CAP), lock=True)
        img = Image.fromarray(np.clip(b + 0.5, 0, 255).astype(np.uint8), "RGBA")
    return img


def tight_box(img: Image.Image, threshold: int = 24) -> tuple[int, int, int, int]:
    """Bounding box of the visible emblem, used to centre it optically."""
    a = np.asarray(img)[..., 3]
    ys, xs = np.where(a > threshold)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def over(dst: Image.Image, src: Image.Image, xy: tuple[int, int], opacity: float = 1.0) -> None:
    """Alpha-composite src on dst (RGB or RGBA) at xy with an extra opacity."""
    if opacity < 1.0:
        src = src.copy()
        al = src.getchannel("A").point(lambda v: int(v * opacity))
        src.putalpha(al)
    if dst.mode == "RGB":
        dst.paste(src, xy, src)
    else:
        dst.alpha_composite(src, xy)


def radial_glow(w: int, h: int, cx: float, cy: float, radius: float, color: tuple[int, int, int], strength: float) -> Image.Image:
    """Soft round glow as an RGBA layer: `color` at `strength` (0..1) in the middle, fading smoothly to nothing."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / (radius * radius)
    a = np.clip(np.exp(-d2 * 2.2) - 0.0123, 0, 1) * strength  # shifted so it reaches exactly 0 at d = 1
    out = np.zeros((h, w, 4), np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = color[0], color[1], min(color[1], color[2])  # no blue lean: stays in the red family
    out[..., 3] = np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def square(size: int) -> Image.Image:
    """The still emblem cropped to its visible bounds and centred in a square of `size` pixels."""
    full = layer("full", 1024)
    x0, y0, x1, y1 = tight_box(full, 12)
    side = max(x1 - x0, y1 - y0)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.alpha_composite(full.crop((x0, y0, x1, y1)), ((side - (x1 - x0)) // 2, (side - (y1 - y0)) // 2))
    a = np.asarray(sq).astype(np.float32)
    a[..., :3] *= a[..., 3:4] / 255.0
    pm = Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), "RGBA").resize((size, size), Image.LANCZOS)
    b = np.asarray(pm).astype(np.float32)
    b[..., :3] = _family(np.clip(b[..., :3] * 255.0 / np.maximum(b[..., 3:4], 1.0), 0, WHITE_CAP), lock=True)
    return Image.fromarray(np.clip(b + 0.5, 0, 255).astype(np.uint8), "RGBA")
