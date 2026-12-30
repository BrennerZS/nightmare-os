#!/usr/bin/env python3
"""Generates every branding asset into branding/dist from branding/src/tokens.json.

Needs: Pillow, grub-mkfont (grub-common) and a JetBrains Mono installation (found with fc-match).
Run: python3 branding/src/generate.py [--out DIR]
Output is deterministic: the test suite regenerates it and compares with the committed copy.
"""

from __future__ import annotations

import argparse
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "identity" / "src"))
from nightmare_identity.issue import vt_kernel_params  # noqa: E402  (single source of the console palette)

sys.path.insert(0, str(HERE))
import emblem  # noqa: E402

PLYMOUTH_EMBLEM = 512  # side of the emblem layers shipped to Plymouth (the script scales them to the screen)


def tokens() -> dict:
    return json.loads((HERE / "tokens.json").read_text(encoding="utf-8"))


def rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def font_file(spec: str) -> str:
    out = subprocess.run(["fc-match", "-f", "%{file}", spec], capture_output=True, text=True, check=True).stdout
    if "JetBrains" not in out:
        raise SystemExit(f"font not found for {spec!r} (fc-match returned {out!r}); install fonts-jetbrains-mono")
    return out


# ------------------------------------------------------------------------------------- mark


# The mark is the project emblem (branding/src/emblem.py, from assets/emblem-source.png): a guardian
# helmet with a silver star, a red halo ring and red eyes.


def emblem_square(size: int) -> Image.Image:
    return emblem.square(size)


def draw_mark(img: Image.Image, x: float, y: float, size: int, opacity: float = 1.0) -> None:
    emblem.over(img, emblem_square(size), (int(x), int(y)), opacity)


def mark_svg(colors: dict) -> str:
    import base64
    from io import BytesIO

    buf = BytesIO()
    emblem_square(256).save(buf, "PNG", optimize=True)
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 256 256" width="256" height="256" role="img" aria-label="Nightmare OS emblem">\n'
        f'  <rect width="256" height="256" fill="{colors["black"]}"/>\n'
        f'  <image width="256" height="256" xlink:href="data:image/png;base64,{data}"/>\n</svg>\n'
    )


def text(d: ImageDraw.ImageDraw, xy: tuple[float, float], s: str, font: ImageFont.FreeTypeFont, fill: str, tracking: float = 0.0) -> float:
    """Draw text with letter spacing; returns the end x."""
    x, y = xy
    for ch in s:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + tracking
    return x


def canvas(w: int, h: int, color: str) -> Image.Image:
    return Image.new("RGBA", (w, h), rgb(color) + (255,))


# ------------------------------------------------------------------------------------ images


def make_background(t: dict, w: int, h: int) -> Image.Image:
    """Decoration only: the desktop's red storm with the emblem on the right, darkened towards the left so
    the menu stays readable. Text, rule and menu are theme components placed relative to the screen."""
    import plasma  # same scene as the desktop and the login screen

    img = plasma.scene(w, h, emblem_at=(0.76, 0.46), emblem_scale=0.70)
    # Flat theme black on the left, where the menu is; the art fades in from 45% of the width.
    ramp = [max(0, min(255, int((x / w - 0.45) / 0.27 * 255))) for x in range(w)]
    shade = Image.new("L", (w, 1))
    shade.putdata(ramp)
    shade = shade.resize((w, h))
    out = Image.composite(img, Image.new("RGB", (w, h), rgb(t["colors"]["black"])), shade)
    # Keep every pixel in the palette's red-to-orange hue family (hue 345..30): blends of sparks and
    # metal highlights would otherwise drift to yellow or magenta.
    px = np.array(out, dtype=np.int16)
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    warm = (r >= g) & (g > b)
    g[warm] = np.minimum(g, b + (r - b) * 9 // 20)[warm]
    cold = (r >= b) & (b > g)
    b[cold] = np.minimum(b, g + (r - g) // 5)[cold]
    return Image.fromarray(px.astype(np.uint8), "RGB").convert("RGBA")


def make_mark_png(t: dict, size: int) -> Image.Image:
    # GRUB does not rescale image components reliably, so ship the exact size. Flattened on the theme
    # black: at 64 px the thin strokes are mostly partial alpha, and the menu background there is flat black.
    flat = canvas(size, size, t["colors"]["black"])
    flat.alpha_composite(emblem_square(size))
    return emblem.finish_rgb(flat).convert("RGBA")


def make_rule(color: str) -> Image.Image:
    return Image.new("RGBA", (4, 4), rgb(color) + (255,))


def make_select(color: str) -> Image.Image:
    return Image.new("RGBA", (8, 8), rgb(color) + (255,))


def make_syslinux_splash(t: dict, regular: str, bold: str) -> Image.Image:
    w, h = t["boot"]["syslinux_splash"]
    c = t["colors"]
    img = canvas(w, h, c["black"])
    d = ImageDraw.Draw(img)
    draw_mark(img, 24, 18, 56)
    title = ImageFont.truetype(bold, 26)
    small = ImageFont.truetype(regular, 12)
    text(d, (92, 24), "NIGHTMARE OS", title, c["white"], tracking=3)
    text(d, (92, 58), "ADVANCED OPERATIONS PLATFORM", small, c["gray"], tracking=1)
    d.rectangle([16, 90, 19, 440], fill=rgb(c["red"]))
    text(d, (24, 452), t["slogan_ascii"], small, c["gray"], tracking=1)
    return emblem.finish_rgb(img)


def ember_sprite() -> Image.Image:
    """16x16 ember: orange core, red falloff, transparent edge."""
    n = 16
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    d = np.sqrt((xx - 7.5) ** 2 + (yy - 7.5) ** 2) / 7.5
    a = np.clip(1.0 - d, 0, 1) ** 1.6
    core = np.clip(1.0 - d * 2.2, 0, 1)
    out = np.zeros((n, n, 4), np.uint8)
    out[..., 0] = 255
    out[..., 1] = np.clip(60 + core * 60, 0, 255).astype(np.uint8)  # between red #E32636 and orange #FF781F
    out[..., 2] = np.clip(30 - core * 0, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def make_plymouth(t: dict, out: Path, regular: str, bold: str) -> None:
    c = t["colors"]
    out.mkdir(parents=True, exist_ok=True)
    for name, layer in (("emblem.png", "base"), ("halo.png", "halo"), ("eyes.png", "eyes")):
        emblem.layer(layer, PLYMOUTH_EMBLEM).save(out / name, optimize=True)
    ember_sprite().save(out / "ember.png")
    Image.new("RGBA", (8, 2), rgb(c["red"]) + (255,)).save(out / "scan.png")
    word = Image.new("RGBA", (520, 56), (0, 0, 0, 0))
    wd = ImageDraw.Draw(word)
    end = text(wd, (4, 4), "NIGHTMARE OS", ImageFont.truetype(bold, 34), c["white"], tracking=5)
    word.crop((0, 0, int(end) + 1, 56)).save(out / "wordmark.png")  # no empty right margin, so centring is exact
    Image.new("RGBA", (400, 3), rgb(c["black-secondary"]) + (255,)).save(out / "bar-track.png")
    Image.new("RGBA", (400, 3), rgb(c["red"]) + (255,)).save(out / "bar-fill.png")
    (out / "nightmare.plymouth").write_text(
        "[Plymouth Theme]\nName=Nightmare\nDescription=NIGHTMARE OS boot splash: animated emblem, red halo, embers and a thin progress bar\n"
        "ModuleName=script\n\n[script]\nImageDir=/usr/share/plymouth/themes/nightmare\n"
        "ScriptFile=/usr/share/plymouth/themes/nightmare/nightmare.script\n",
        encoding="utf-8",
    )
    shutil.copyfile(HERE / "plymouth" / "nightmare.script", out / "nightmare.script")


# ------------------------------------------------------------------------------------- fonts


def pf2_name(path: Path) -> str:
    """Font name stored in a PF2 file (the string theme.txt must use)."""
    data = path.read_bytes()
    if data[:4] != b"FILE":
        raise ValueError(f"{path} is not a PF2 file")
    pos = 4 + 4 + 4  # 'FILE' + length + 'PFF2'
    while pos + 8 <= len(data):
        tag, length = data[pos : pos + 4], struct.unpack(">I", data[pos + 4 : pos + 8])[0]
        if tag == b"NAME":
            return data[pos + 8 : pos + 8 + length].rstrip(b"\x00").decode("ascii")
        if tag == b"DATA":
            break
        pos += 8 + length
    raise ValueError(f"{path} has no NAME section")


def make_font(ttf: str, out: Path, size: int, family: str, bold: bool) -> str:
    cmd = ["grub-mkfont", "-s", str(size), "-n", family, "-o", str(out)]
    if bold:
        cmd.append("--bold")
    subprocess.run([*cmd, ttf], check=True, capture_output=True)
    return pf2_name(out)


def theme_txt(t: dict, regular_name: str, bold_name: str) -> str:
    c = t["colors"]
    return f'''# NIGHTMARE OS GRUB theme. Generated by branding/src/generate.py. Do not edit.
# Palette: black {c["black"]}, white {c["white"]}, gray {c["gray"]}, red {c["red"]}, orange {c["orange"]}.
desktop-image: "background.png"
desktop-image-scale-method: "crop"
desktop-color: "{c["black"]}"
terminal-font: "{regular_name}"
title-text: ""

+ image {{
  left = 5%
  top = 7%
  width = 4
  height = 80%
  file = "rule.png"
}}

+ image {{
  left = 8%
  top = 7%
  width = 64
  height = 64
  file = "mark.png"
}}

+ label {{
  left = 8%+84
  top = 7%
  width = 60%
  height = 34
  font = "{bold_name}"
  color = "{c["white"]}"
  text = "NIGHTMARE OS"
}}

+ label {{
  left = 8%+84
  top = 7%+36
  width = 60%
  height = 24
  font = "{regular_name}"
  color = "{c["gray"]}"
  text = "ADVANCED OPERATIONS PLATFORM"
}}

+ label {{
  left = 8%
  top = 94%
  width = 84%
  height = 24
  font = "{regular_name}"
  color = "{c["gray"]}"
  text = "{t["slogan_ascii"]}"
}}

+ boot_menu {{
  left = 8%
  top = 22%
  width = 84%
  height = 54%
  item_font = "{regular_name}"
  selected_item_font = "{bold_name}"
  item_color = "{c["white"]}"
  selected_item_color = "{c["black"]}"
  item_height = 44
  item_padding = 16
  item_spacing = 8
  icon_width = 0
  icon_height = 0
  item_icon_space = 0
  selected_item_pixmap_style = "select_*.png"
  scrollbar = false
}}

+ label {{
  id = "__timeout__"
  left = 8%+14
  top = 79%
  width = 70%
  height = 24
  font = "{regular_name}"
  color = "{c["orange"]}"
  text = "Iniciando a opcao selecionada em %d segundos. Qualquer tecla pausa a contagem."
}}

+ label {{
  left = 8%
  top = 87%
  width = 84%
  height = 24
  font = "{regular_name}"
  color = "{c["gray"]}"
  text = "Setas: escolher    Enter: iniciar    E: editar    C: linha de comando    atalhos: L U I S R"
}}
'''


# ------------------------------------------------------------------------------------ driver


def generate(out: Path) -> list[Path]:
    t = tokens()
    c = t["colors"]
    regular, bold = font_file(t["fonts"]["mono_regular"]), font_file(t["fonts"]["mono_bold"])
    if out.exists():
        shutil.rmtree(out)
    grub = out / "grub"
    theme = grub / "themes" / "nightmare"
    theme.mkdir(parents=True)
    (grub / "fonts").mkdir()
    w, h = t["boot"]["background"]
    make_background(t, w, h).convert("RGB").save(theme / "background.png")
    make_mark_png(t, 64).save(theme / "mark.png")
    make_rule(c["red"]).save(theme / "rule.png")
    make_select(c["orange"]).save(theme / "select_c.png")
    rn = make_font(regular, grub / "fonts" / "nightmare-regular.pf2", t["boot"]["grub_regular_size"], "Nightmare", False)
    bn = make_font(bold, grub / "fonts" / "nightmare-bold.pf2", t["boot"]["grub_bold_size"], "Nightmare", True)
    if rn == bn:
        raise SystemExit(f"regular and bold fonts have the same name {rn!r}: theme.txt could not tell them apart")
    (theme / "theme.txt").write_text(theme_txt(t, rn, bn), encoding="utf-8")

    (out / "syslinux").mkdir()
    make_syslinux_splash(t, regular, bold).save(out / "syslinux" / "splash.png")

    make_plymouth(t, out / "airootfs" / "usr" / "share" / "plymouth" / "themes" / "nightmare", regular, bold)

    share = out / "airootfs" / "usr" / "share" / "nightmare" / "branding"
    share.mkdir(parents=True)
    (share / "mark.svg").write_text(mark_svg(c), encoding="utf-8")
    (share / "palette.json").write_text(json.dumps(c, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lic = out / "airootfs" / "usr" / "share" / "licenses" / "nightmare-branding"
    lic.mkdir(parents=True)
    shutil.copyfile(HERE / "THIRD-PARTY-NOTICES.txt", lic / "THIRD-PARTY-NOTICES.txt")

    (out / "kernel-params.txt").write_text(vt_kernel_params() + "\n", encoding="utf-8")
    sys.path.insert(0, str(HERE))
    import plasma  # desktop colour schemes and wallpaper, same tokens

    for rel, data in plasma.files().items():
        dest = out / "airootfs" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return sorted(p for p in out.rglob("*") if p.is_file())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "branding" / "dist")
    args = ap.parse_args()
    files = generate(args.out)
    print(f"generated {len(files)} files in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
