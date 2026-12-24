#!/usr/bin/env python3
"""Generate the Plasma and Konsole colour files and the wallpaper from branding/src/tokens.json.

Output goes to branding/dist/airootfs. Run: python3 branding/src/plasma.py (a test checks it is current)."""

from __future__ import annotations

import json
import random
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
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
        "ForegroundNormal": c(fg), "ForegroundInactive": c("gray"), "ForegroundActive": c("orange"),
        "ForegroundLink": c("orange"), "ForegroundVisited": c("orange-dark"),
        "ForegroundNegative": c("red"), "ForegroundNeutral": c("orange"), "ForegroundPositive": c("white"),
        "DecorationFocus": c("red"), "DecorationHover": c("orange"),
    }
    d.update(extra or {})
    return f"[Colors:{title}]\n" + "".join(f"{k}={v}\n" for k, v in d.items()) + "\n"


def color_scheme() -> str:
    sel = {"BackgroundNormal": c("red-dark"), "BackgroundAlternate": c("red-dark"), "ForegroundNormal": c("white"), "ForegroundInactive": c("white"), "ForegroundActive": c("white"), "ForegroundLink": c("white"), "ForegroundVisited": c("white"), "ForegroundNegative": c("white"), "ForegroundNeutral": c("white"), "ForegroundPositive": c("white"), "DecorationFocus": c("orange"), "DecorationHover": c("orange")}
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


def scene(w: int, h: int, seed: int = 7) -> Image.Image:
    """Cinematic city at night: red moon, fog, three skyline depths, rain, vignette, grain. Palette hues only."""
    r = random.Random(seed)
    s = h / 1080
    img = Image.new("RGB", (w, h), rgb("black"))
    d = ImageDraw.Draw(img)
    for y in range(h):  # sky: black at the top, deep red near the horizon
        t = y / h
        k = max(0.0, 1 - abs(t - 0.66) / 0.55) ** 1.6
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * k * 0.55) for a, b in zip(rgb("black"), rgb("red-dark"))))
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    mx, my, mr = int(w * 0.68), int(h * 0.30), int(h * 0.11)
    gd.ellipse([mx - mr * 3, my - mr * 3, mx + mr * 3, my + mr * 3], fill=rgb("red-dark"))
    gd.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=rgb("red"))
    glow = glow.filter(ImageFilter.GaussianBlur(int(90 * s)))
    img = ImageChops.add(img, glow.point(lambda v: int(v * 0.8)))
    d = ImageDraw.Draw(img)
    d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=rgb("red"))
    # skyline, far to near; far layers are fogged by blending toward the horizon colour
    layers = [("red-dark", 0.70, 0.22, 0.0), ("black-secondary", 0.78, 0.32, 0.05), ("black", 0.90, 0.42, 0.12)]
    for name, base, mh, lit in layers:
        x = -20
        while x < w:
            bw, bh = int(r.randint(40, 130) * s), int(r.randint(60, int(h * mh)))
            top = int(h * base) - bh
            d.rectangle([x, top, x + bw, h], fill=tuple(v // 2 for v in rgb(name)) if name == "red-dark" else rgb(name))
            if lit:
                for wy in range(top + int(12 * s), int(h * base) - 8, max(int(16 * s), 6)):
                    for wx in range(x + int(8 * s), x + bw - int(10 * s), max(int(14 * s), 6)):
                        if r.random() < lit:
                            d.rectangle([wx, wy, wx + int(5 * s), wy + int(8 * s)], fill=rgb("orange-dark" if r.random() < 0.7 else "orange"))
            x += bw + r.randint(2, 8)
    fog = Image.new("L", (w, h), 0)
    fd = ImageDraw.Draw(fog)
    for i in range(8):
        y0 = int(h * (0.62 + 0.04 * i))
        fd.ellipse([-w * 0.2, y0, w * 1.2, y0 + int(h * 0.12)], fill=26)
    fog = fog.filter(ImageFilter.GaussianBlur(int(60 * s)))
    img = Image.composite(Image.new("RGB", (w, h), rgb("red-dark")), img, fog)
    d = ImageDraw.Draw(img)
    for _ in range(int(260 * s * s * (w / 1920))):  # rain streaks, thin and short
        x, y = r.randint(0, w), r.randint(0, h)
        d.line([(x, y), (x - int(6 * s), y + int(26 * s))], fill=rgb("gray") if r.random() < 0.15 else rgb("black-secondary"), width=1)
    vig = Image.new("L", (w, h), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([-w * 0.15, -h * 0.25, w * 1.15, h * 1.25], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(int(180 * s)))
    img = Image.composite(img, Image.new("RGB", (w, h), rgb("black")), vig)
    return img


def wallpaper(w: int = 1920, h: int = 1080) -> bytes:
    buf = BytesIO()
    scene(w, h).save(buf, "PNG", optimize=True)
    return buf.getvalue()


def jpeg(w: int, h: int, blur: int = 0, quality: int = 88) -> bytes:
    img = scene(w, h)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()


WALL_META = json.dumps({"KPlugin": {"Id": "Nightmare", "Name": "Nightmare", "Authors": [{"Name": "Nightmare OS Project"}], "License": "GPL-3.0-or-later"}, "KPackageStructure": "Wallpaper/Images"}, indent=4) + "\n"


def files() -> dict[str, bytes]:
    return {
        "usr/share/color-schemes/Nightmare.colors": color_scheme().encode(),
        "usr/share/konsole/Nightmare.colorscheme": konsole_scheme().encode(),
        "usr/share/konsole/Nightmare.profile": konsole_profile().encode(),
        "usr/share/wallpapers/Nightmare/metadata.json": WALL_META.encode(),
        "usr/share/wallpapers/Nightmare/contents/images/1920x1080.png": wallpaper(),
        "usr/share/wallpapers/Nightmare/contents/images/2560x1440.jpg": jpeg(2560, 1440),
        "usr/share/wallpapers/Nightmare/contents/images/3840x2160.jpg": jpeg(3840, 2160),
        "usr/share/sddm/themes/nightmare/background.jpg": jpeg(1920, 1080, blur=6),
    }


def main() -> None:
    for rel, data in files().items():
        p = DIST / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        print("wrote", p.relative_to(HERE.parent.parent))


if __name__ == "__main__":
    main()
