#!/usr/bin/env python3
"""Generate the Plasma and Konsole colour files and the wallpaper from branding/src/tokens.json.

Output goes to branding/dist/airootfs. Run: python3 branding/src/plasma.py (a test checks it is current)."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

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


def scene(w: int, h: int, seed: int = 7) -> Image.Image:
    """Command Seal: an institutional, government-grade background. Graphite gradient,
    fine engineering grid, a concentric seal with a five-point star, a red service band.
    Serious, symmetric, flat. Palette hues only."""
    import math

    s = h / 1080
    img = Image.new("RGB", (w, h), rgb("black"))
    d = ImageDraw.Draw(img)
    for y in range(h):  # graphite field: black at the top, lifted steel near the bottom
        t = y / h
        k = (t ** 1.8) * 0.28
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(rgb("black"), rgb("gray"))))
    # fine engineering grid, barely visible
    step = int(36 * s)
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=(18, 18, 18), width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=(18, 18, 18), width=1)
    # the seal: concentric rings, radial ticks, five-point star
    cx, cy = w // 2, int(h * 0.46)
    r_out = int(h * 0.30)
    lw = max(2, int(2 * s))
    for radius, name in ((r_out, "gray"), (int(r_out * 0.86), "red-dark"), (int(r_out * 0.60), "gray")):
        dim = tuple(int(v * 0.55) for v in rgb(name))
        d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], outline=dim, width=lw)
    tick_r1 = int(r_out * 0.60)
    for deg in range(0, 360, 6):
        a = math.radians(deg)
        if deg % 30 == 0:
            tick_r0 = int(r_out * 0.92)
            shade = tuple(int(v * 0.55) for v in rgb("gray"))
        else:
            tick_r0 = int(r_out * 0.86)
            shade = tuple(int(v * 0.35) for v in rgb("gray"))
        d.line([cx + tick_r0 * math.cos(a), cy + tick_r0 * math.sin(a),
                cx + tick_r1 * math.cos(a), cy + tick_r1 * math.sin(a)], fill=shade, width=max(1, int(1.4 * s)))
    # five-point star, government style: drawn between the inner rings
    star_r = int(r_out * 0.34)
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        rad = star_r if i % 2 == 0 else int(star_r * 0.42)
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(pts, fill=rgb("black-secondary"), outline=tuple(int(v * 0.9) for v in rgb("gray")))
    # service band: thin red rule above the base, flag-style
    d.rectangle([0, h - int(10 * s), w, h - int(8 * s)], fill=rgb("red-dark"))
    d.rectangle([0, h - int(8 * s), w, h], fill=rgb("black"))
    # vignette keeps the edges deep and the centre readable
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
