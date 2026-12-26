#!/usr/bin/env python3
"""Renders stills of the Plymouth animation with Pillow, using the same maths as plymouth/nightmare.script.

This is a preview, not Plymouth: it shows the intended look at a few moments. Run:
    python3 branding/src/boot_preview.py [--out docs/evidence]
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image, ImageFont

import emblem

HERE = Path(__file__).resolve().parent
THEME = HERE.parent / "dist" / "airootfs" / "usr" / "share" / "plymouth" / "themes" / "nightmare"
EMBERS = 28


def ramp(a, b, v):
    if v <= a:
        return 0.0
    if v >= b:
        return 1.0
    x = (v - a) / (b - a)
    return x * x * (3 - 2 * x)


def rand01(n):
    v = math.sin(n * 12.9898) * 43758.5453
    r = v - int(v)
    return r + 1 if r < 0 else r


def clamp01(v):
    return max(0.0, min(1.0, v))


def scaled(name: str, w: int, h: int) -> Image.Image:
    return Image.open(THEME / name).convert("RGBA").resize((w, h), Image.BILINEAR)


def frame(t: float, w: int = 1280, h: int = 720, progress: float = 0.0) -> Image.Image:
    cx, sc = w / 2, h / 1080
    img = Image.new("RGBA", (w, h), (5, 5, 5, 255))
    eh = int(h * 0.50)
    ex, ey = int(cx - eh / 2), int(h * 0.07)
    bob = math.sin(t * 0.9) * 4 * sc
    y = int(ey + bob)
    emblem.over(img, scaled("emblem.png", eh, eh), (ex, y), ramp(0.2, 3.0, t))
    emblem.over(img, scaled("halo.png", eh, eh), (ex, y), clamp01(ramp(1.4, 3.4, t) * (0.55 + 0.45 * math.sin(t * 2.6))))
    flick = 0.78 + 0.14 * math.sin(t * 11) + 0.08 * math.sin(t * 27.3)
    if t < 3.4:
        flick *= 0.55 + 0.45 * math.sin(t * 45)
    ph = t / 5.3 - int(t / 5.3)
    if t > 4 and ph > 0.96:
        flick = 0.12
    emblem.over(img, scaled("eyes.png", eh, eh), (ex, y), clamp01(ramp(2.6, 2.9, t) * flick))
    word = Image.open(THEME / "wordmark.png").convert("RGBA")
    emblem.over(img, word, (int(cx - word.width / 2), int(h * 0.61)), ramp(1.6, 3.2, t))
    ember = Image.open(THEME / "ember.png").convert("RGBA")
    span, gate = h * 0.85, ramp(1.5, 4.0, t)
    for j in range(EMBERS):
        r1, r2, r3, r4 = (rand01(j * 4 + i) for i in (1, 2, 3, 4))
        m = t * (22 + r2 * 46) * sc + r3 * span
        m -= int(m / span) * span
        px = cx + (r1 - 0.5) * w * 0.62 + math.sin(t * 0.8 + r3 * 6.28) * 12 * sc
        py = h * 0.93 - m
        op = clamp01(math.sin(m / span * 3.14159) * (0.35 + 0.65 * r4) * gate)
        if op > 0.01:
            emblem.over(img, ember, (int(px - 8), int(py - 8)), op)
    scan = Image.new("RGBA", (w, 2), (227, 38, 54, 255))
    sp = t / 4 - int(t / 4)
    emblem.over(img, scan, (0, min(h - 2, int(sp * h))), 0.10 * ramp(1.0, 2.0, t))
    track = Image.open(THEME / "bar-track.png").convert("RGBA")
    bx, by = int(cx - track.width / 2), int(h * 0.91)
    emblem.over(img, track, (bx, by), ramp(1.0, 2.0, t))
    fw = max(2, int(track.width * progress))
    emblem.over(img, Image.open(THEME / "bar-fill.png").convert("RGBA").resize((fw, 3)), (bx, by), ramp(1.0, 2.0, t))
    return img.convert("RGB")


MOMENTS = ((0.9, 0.05), (2.2, 0.20), (3.0, 0.45), (7.1, 0.80))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=HERE.parents[1] / "docs" / "evidence")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for i, (t, p) in enumerate(MOMENTS):
        frame(t, progress=p).save(args.out / f"boot-anim-{i}.png")
    print(f"wrote {len(MOMENTS)} stills in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
