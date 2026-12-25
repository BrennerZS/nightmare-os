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

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "identity" / "src"))
from nightmare_identity.issue import vt_kernel_params  # noqa: E402  (single source of the console palette)

SS = 4  # supersampling factor for shapes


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


# The mark: a red crescent (night) cut by a thin orange slash (the terminal "/"), on a 100x100 grid.
CRESCENT_OUTER = (50.0, 50.0, 42.0)  # cx, cy, r
CRESCENT_CUT = (66.0, 42.0, 34.0)
SLASH = ((12.0, 88.0), (88.0, 12.0), 3.4)  # start, end, half thickness


def slash_polygon(x: float, y: float, size: float) -> list[tuple[float, float]]:
    (x0, y0), (x1, y1), half = SLASH
    dx, dy = x1 - x0, y1 - y0
    length = (dx * dx + dy * dy) ** 0.5
    nx, ny = -dy / length * half, dx / length * half
    raw = [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]
    return [(x + px * size / 100, y + py * size / 100) for px, py in raw]


def draw_mark(img: Image.Image, colors: dict, x: float, y: float, size: float, tint: str | None = None) -> None:
    layer = Image.new("RGBA", (img.width * SS, img.height * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    k = size * SS / 100

    def circle(cx: float, cy: float, r: float, fill: tuple[int, ...]) -> None:
        d.ellipse([(x * SS + (cx - r) * k, y * SS + (cy - r) * k), (x * SS + (cx + r) * k, y * SS + (cy + r) * k)], fill=fill)

    circle(*CRESCENT_OUTER, rgb(colors[tint or "red"]) + (255,))
    circle(*CRESCENT_CUT, (0, 0, 0, 0))  # ImageDraw on RGBA writes the value, so this clears the pixels
    d.polygon(slash_polygon(x * SS, y * SS, size * SS), fill=rgb(colors[tint or "orange"]) + (255,))
    layer = layer.resize(img.size, Image.BOX)
    img.alpha_composite(layer)


def mark_svg(colors: dict) -> str:
    ox, oy, orad = CRESCENT_OUTER
    cx, cy, crad = CRESCENT_CUT
    slash = " ".join(f"{px:.2f},{py:.2f}" for px, py in slash_polygon(0, 0, 100))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="256" height="256" role="img" aria-label="Nightmare OS mark">\n'
        f'  <defs><mask id="cut"><rect width="100" height="100" fill="#fff"/><circle cx="{cx:g}" cy="{cy:g}" r="{crad:g}" fill="#000"/></mask></defs>\n'
        f'  <rect width="100" height="100" fill="{colors["black"]}"/>\n'
        f'  <circle cx="{ox:g}" cy="{oy:g}" r="{orad:g}" fill="{colors["red"]}" mask="url(#cut)"/>\n'
        f'  <polygon points="{slash}" fill="{colors["orange"]}"/>\n</svg>\n'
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
    """Decoration only. Text, mark and rule are theme components placed relative to the screen, so
    they stay aligned at every resolution and aspect ratio (a baked-in layout drifts under 'crop')."""
    c = t["colors"]
    img = canvas(w, h, c["black"])
    wm = int(900 * h / 1080)
    draw_mark(img, {**c, "red": c["black-secondary"], "orange": c["black-secondary"]}, w - wm * 0.92, h * 0.5 - wm / 2, wm)
    return img


def make_mark_png(t: dict, size: int) -> Image.Image:
    big = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    draw_mark(big, t["colors"], 0, 0, size * 4)
    return big.resize((size, size), Image.BOX)  # GRUB does not rescale image components reliably


def make_rule(color: str) -> Image.Image:
    return Image.new("RGBA", (4, 4), rgb(color) + (255,))


def make_select(color: str) -> Image.Image:
    return Image.new("RGBA", (8, 8), rgb(color) + (255,))


def make_syslinux_splash(t: dict, regular: str, bold: str) -> Image.Image:
    w, h = t["boot"]["syslinux_splash"]
    c = t["colors"]
    img = canvas(w, h, c["black"])
    d = ImageDraw.Draw(img)
    draw_mark(img, c, 24, 18, 56)
    title = ImageFont.truetype(bold, 26)
    small = ImageFont.truetype(regular, 12)
    text(d, (92, 24), "NIGHTMARE OS", title, c["white"], tracking=3)
    text(d, (92, 58), "ADVANCED OPERATIONS PLATFORM", small, c["gray"], tracking=1)
    d.rectangle([16, 90, 19, 440], fill=rgb(c["red"]))
    text(d, (24, 452), t["slogan_ascii"], small, c["gray"], tracking=1)
    return img.convert("RGB")


def make_plymouth(t: dict, out: Path, regular: str, bold: str) -> None:
    c = t["colors"]
    out.mkdir(parents=True, exist_ok=True)
    mark = canvas(192 * 2, 192 * 2, c["black"])
    draw_mark(mark, c, 0, 0, 192 * 2)
    mark = mark.resize((192, 192), Image.BOX)
    mark.save(out / "mark.png", optimize=False)
    word = Image.new("RGBA", (520, 56), (0, 0, 0, 0))
    wd = ImageDraw.Draw(word)
    text(wd, (4, 4), "NIGHTMARE OS", ImageFont.truetype(bold, 34), c["white"], tracking=5)
    word.save(out / "wordmark.png")
    Image.new("RGBA", (400, 4), rgb(c["black-secondary"]) + (255,)).save(out / "bar-track.png")
    Image.new("RGBA", (400, 4), rgb(c["red"]) + (255,)).save(out / "bar-fill.png")
    (out / "nightmare.plymouth").write_text(
        "[Plymouth Theme]\nName=Nightmare\nDescription=NIGHTMARE OS boot splash: black, white, red and orange\n"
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
