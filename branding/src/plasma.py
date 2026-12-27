#!/usr/bin/env python3
"""Generate the Plasma and Konsole colour files and the wallpaper from branding/src/tokens.json.

Output goes to branding/dist/airootfs. Run: python3 branding/src/plasma.py (a test checks it is current)."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

import sys

from PIL import ImageChops, Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import emblem  # noqa: E402
DIST = HERE.parent / "dist" / "airootfs"
TOK = json.loads((HERE / "tokens.json").read_text())["colors"]


def rgb(name: str) -> tuple[int, int, int]:
    h = TOK[name].lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def c(name: str) -> str:
    return "%d,%d,%d" % rgb(name)


def section(title: str, bg: str, alt: str, fg: str = "white", extra: dict | None = None) -> str:
    d = {
        "BackgroundNormal": c(bg), "BackgroundAlternate": c(alt),
        "ForegroundNormal": c(fg), "ForegroundInactive": c("gray"), "ForegroundActive": c("white"),
        "ForegroundLink": c("white"), "ForegroundVisited": c("gray"), "ForegroundNegative": c("red"),
        "ForegroundNeutral": c("gray"), "ForegroundPositive": c("white"),
        "DecorationFocus": c("red"), "DecorationHover": c("red-dark"),
    }
    d.update(extra or {})
    return f"[Colors:{title}]\n" + "".join(f"{k}={v}\n" for k, v in d.items()) + "\n"


def color_scheme() -> str:
    sel = {"BackgroundNormal": c("red-dark"), "BackgroundAlternate": c("red-dark"), "ForegroundNormal": c("white"), "ForegroundInactive": c("white"), "ForegroundActive": c("white"), "ForegroundLink": c("white"), "ForegroundVisited": c("white"), "ForegroundNegative": c("white"), "ForegroundNeutral": c("white"), "ForegroundPositive": c("white"), "DecorationFocus": c("white"), "DecorationHover": c("white")}
    out = "[ColorEffects:Disabled]\nColor=%s\nColorAmount=0\nColorEffect=0\nContrastAmount=0.65\nContrastEffect=1\nIntensityAmount=0.1\nIntensityEffect=2\n\n" % c("gray")
    out += "[ColorEffects:Inactive]\nChangeSelectionColor=true\nColor=%s\nColorAmount=0.025\nColorEffect=2\nContrastAmount=0.1\nContrastEffect=2\nEnable=false\nIntensityAmount=0\nIntensityEffect=0\n\n" % c("gray")
    out += section("Button", "black-secondary", "black")
    out += section("Complementary", "black-secondary", "black")
    out += section("Header", "black-secondary", "black")
    out += section("Selection", "red-dark", "red-dark", extra=sel)
    out += section("Tooltip", "black-secondary", "black")
    out += section("View", "black", "black-secondary")
    out += section("Window", "black-secondary", "black")
    out += "[General]\nColorScheme=Nightmare\nName=Nightmare\nshadeSortColumn=true\n\n[KDE]\ncontrast=4\n\n"
    out += "[WM]\nactiveBackground=%s\nactiveForeground=%s\ninactiveBackground=%s\ninactiveForeground=%s\n" % (c("black"), c("white"), c("black-secondary"), c("gray"))
    return out


def konsole_scheme() -> str:
    names = ["black", "red", "orange", "orange-dark", "red-dark", "red", "gray", "white"]
    out = "[Background]\nColor=%s\n\n[BackgroundIntense]\nColor=%s\n\n[Foreground]\nColor=%s\n\n[ForegroundIntense]\nColor=%s\n\n" % (c("black"), c("black-secondary"), c("white"), c("white"))
    for i, n in enumerate(names):
        out += f"[Color{i}]\nColor={c(n)}\n\n[Color{i}Intense]\nColor={c('white' if n == 'black' else n)}\n\n"
    return out + "[General]\nDescription=Nightmare\nOpacity=1\n"


def konsole_profile() -> str:
    return "[Appearance]\nColorScheme=Nightmare\n\n[General]\nName=Nightmare\nParent=FALLBACK/\n\n[Scrolling]\nHistorySize=10000\n"


def _field(w: int, h: int) -> Image.Image:
    """Graphite field with a barely visible engineering grid."""
    s = h / 1080
    img = Image.new("RGB", (w, h), rgb("black"))
    d = ImageDraw.Draw(img)
    for y in range(h):  # black at the top, lifted steel near the bottom
        t = y / h
        k = (t ** 1.8) * 0.28
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(rgb("black"), rgb("gray"))))
    step = int(36 * s)
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=(18, 18, 18), width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=(18, 18, 18), width=1)
    return img


def scene(w: int, h: int, seed: int = 7, emblem_at: tuple[float, float] | None = (0.5, 0.47), emblem_scale: float = 0.70, show_emblem: bool = True) -> Image.Image:
    """Dark graphite field with the NIGHTMARE OS emblem and a red glow behind it, a thin red service
    band at the bottom, and a vignette. Palette hues only. With show_emblem=False only the glow is drawn
    (the login screen puts the emblem on top as separate, animated layers)."""
    s = h / 1080
    img = _field(w, h).convert("RGBA")
    if emblem_at is not None:
        size = int(h * emblem_scale)
        cx, cy = w * emblem_at[0], h * emblem_at[1]
        img.alpha_composite(emblem.radial_glow(w, h, cx, cy - size * 0.08, size * 0.75, rgb("red-dark"), 0.34))
        if show_emblem:
            sq = emblem.square(size)
            img.alpha_composite(sq, (int(cx - size / 2), int(cy - size / 2)))
    d = ImageDraw.Draw(img)
    d.rectangle([0, h - int(10 * s), w, h - int(8 * s)], fill=rgb("red-dark"))
    d.rectangle([0, h - int(8 * s), w, h], fill=rgb("black"))
    img = img.convert("RGB")
    vig = Image.new("L", (w, h), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([-w * 0.15, -h * 0.25, w * 1.15, h * 1.25], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(int(180 * s)))
    return Image.composite(img, Image.new("RGB", (w, h), rgb("black")), vig)


def wallpaper(w: int = 1920, h: int = 1080) -> bytes:
    buf = BytesIO()
    scene(w, h).save(buf, "PNG", optimize=True)
    return buf.getvalue()


def jpeg(w: int, h: int, blur: int = 0, quality: int = 88, **kw) -> bytes:
    img = scene(w, h, **kw)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _vertical(w: int, h: int, stops: list) -> Image.Image:
    strip = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        for (a, ca), (b, cb) in zip(stops, stops[1:]):
            if a <= t <= b:
                k = (t - a) / (b - a or 1)
                strip.putpixel((0, y), tuple(int(ca[i] + (cb[i] - ca[i]) * k) for i in range(3)))
                break
    return strip.resize((w, h))


def ember(w: int, h: int) -> Image.Image:
    """Dark sky with sparks rising from a red-orange floor. Deterministic (fixed seed)."""
    import random

    rnd = random.Random(7)
    img = _vertical(w, h, [(0.0, (5, 5, 5)), (0.62, (18, 7, 8)), (0.88, (92, 16, 24)), (1.0, (190, 70, 18))])
    sharp = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(sharp)
    s = h / 1080
    for _ in range(520):
        t = rnd.random() ** 2.2  # most sparks stay low
        x, y = rnd.random() * w, h - t * h * 0.92
        r = (rnd.random() ** 3 * 3.4 + 0.5) * s
        heat = 1.0 - t * 0.6
        d.ellipse([x - r, y - r, x + r, y + r], fill=(int(255 * heat), int(125 * heat * rnd.uniform(0.3, 1.0)), int(31 * heat)))
    glow = sharp.filter(ImageFilter.GaussianBlur(7 * s))
    return ImageChops.add(ImageChops.add(img, glow), sharp)


def horizon(w: int, h: int) -> Image.Image:
    """A perspective floor grid under a thin red sunrise."""
    img = _vertical(w, h, [(0.0, (5, 5, 5)), (0.56, (30, 8, 12)), (0.6, (8, 8, 8)), (1.0, (5, 5, 5))])
    lines = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(lines)
    s, hz, cx = h / 1080, int(h * 0.6), w / 2
    r = h * 0.2
    d.ellipse([cx - r, hz - r, cx + r, hz + r], fill=(227, 38, 54))
    for i in range(9):
        y = hz - r * 0.62 + i * r * 0.085
        d.rectangle([cx - r, y, cx + r, y + (1 + i) * 1.1 * s], fill=(0, 0, 0))
    d.rectangle([0, hz, w, h], fill=(0, 0, 0))
    for i in range(-18, 19):
        d.line([(cx + i * w * 0.012, hz), (cx + i * w * 0.14, h)], fill=(120, 20, 32), width=max(1, int(2 * s)))
    step = 0.012
    while step < 1:
        y = hz + step * (h - hz)
        d.line([(0, y), (w, y)], fill=(int(70 + 90 * step), 18, 28), width=max(1, int(2 * s)))
        step *= 1.42
    d.line([(0, hz), (w, hz)], fill=(255, 120, 31), width=max(1, int(3 * s)))
    return ImageChops.add(ImageChops.add(img, lines.filter(ImageFilter.GaussianBlur(9 * s))), lines)


def extra_wallpapers() -> dict[str, bytes]:
    out = {}
    for ident, name, paint in (("NightmareEmber", "Nightmare Brasas", ember), ("NightmareHorizon", "Nightmare Horizonte", horizon)):
        base = f"usr/share/wallpapers/{ident}"
        out[f"{base}/metadata.json"] = WALL_META.replace('"Id": "Nightmare"', f'"Id": "{ident}"').replace('"Name": "Nightmare",', f'"Name": "{name}",').encode()
        for w, h in ((1920, 1080), (3840, 2160)):
            buf = BytesIO()
            paint(w, h).save(buf, "JPEG", quality=88, optimize=True)
            out[f"{base}/contents/images/{w}x{h}.jpg"] = buf.getvalue()
    return out


def png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


WALL_META = json.dumps({"KPlugin": {"Id": "Nightmare", "Name": "Nightmare", "Authors": [{"Name": "Nightmare OS Project"}], "License": "GPL-3.0-or-later"}, "KPackageStructure": "Wallpaper/Images"}, indent=4) + "\n"


def files() -> dict[str, bytes]:
    return {
        **extra_wallpapers(),
        "usr/share/color-schemes/Nightmare.colors": color_scheme().encode(),
        "usr/share/konsole/Nightmare.colorscheme": konsole_scheme().encode(),
        "usr/share/konsole/Nightmare.profile": konsole_profile().encode(),
        "usr/share/wallpapers/Nightmare/metadata.json": WALL_META.encode(),
        "usr/share/wallpapers/Nightmare/contents/images/1920x1080.png": wallpaper(),
        "usr/share/wallpapers/Nightmare/contents/images/2560x1440.jpg": jpeg(2560, 1440),
        "usr/share/wallpapers/Nightmare/contents/images/3840x2160.jpg": jpeg(3840, 2160),
        # Login screen: glow only; the emblem, its pulsing halo and flickering eyes are separate layers the QML animates.
        "usr/share/sddm/themes/nightmare/background.jpg": jpeg(1920, 1080, blur=3, emblem_at=(0.27, 0.5), emblem_scale=0.62, show_emblem=False),
        "usr/share/sddm/themes/nightmare/emblem.png": png_bytes(emblem.layer("base", 640)),
        "usr/share/sddm/themes/nightmare/emblem-halo.png": png_bytes(emblem.layer("halo", 640)),
        "usr/share/sddm/themes/nightmare/emblem-eyes.png": png_bytes(emblem.layer("eyes", 640)),
    }


def main() -> None:
    for rel, data in files().items():
        p = DIST / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        print("wrote", p.relative_to(HERE.parent.parent))


if __name__ == "__main__":
    main()
