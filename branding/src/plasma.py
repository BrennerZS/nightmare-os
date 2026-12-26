#!/usr/bin/env python3
"""Generate the Plasma and Konsole colour files and the wallpaper from branding/src/tokens.json.

Output goes to branding/dist/airootfs. Run: python3 branding/src/plasma.py (a test checks it is current)."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

import sys

from PIL import Image, ImageDraw, ImageFilter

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


def png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, "PNG", optimize=True)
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
