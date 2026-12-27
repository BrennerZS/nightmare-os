#!/usr/bin/env python3
"""Generate the Plasma desktop theme "Nightmare Glass" (SVG 9-patch frames, metadata, colors).

Output: desktop/airootfs/usr/share/plasma/desktoptheme/NightmareGlass/ (committed; this script is the source).
Run from the repository root:  python3 desktop/tools/gen_glass_theme.py

Each frame is a 3x3 grid of tiles (ids: topleft top topright left center right bottomleft bottom bottomright).
Only `center` is scaled by Plasma; edges are tiled, corners are drawn at native size. A tile is a 1px hairline
ring path plus a translucent fill path. `mask-*` frames (black) tell KWin where to blur. `floating-*` frames and
`floating-hint-*-margin` are used by Plasma 6 for floating panels. `hint-*-margin` give the content padding.

Palette only: fill #101010 (surface), hairline #F5F5F5 at low alpha. NOT verified in a real Plasma session.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "desktop/airootfs/usr/share/plasma/desktoptheme/NightmareGlass"
sys.path.insert(0, str(ROOT / "branding/src"))
import plasma  # noqa: E402

SURFACE, HAIRLINE = "#101010", "#F5F5F5"
POSITIONS = ("topleft", "top", "topright", "left", "center", "right", "bottomleft", "bottom", "bottomright")


def tile(pos: str, r: int, fill: str, fill_op: float, hair_op_top: float, hair_op: float, mask: bool) -> str:
    """Geometry of one tile, in tile coordinates (r x r)."""
    k = r - 1
    shapes = {  # pos -> (outer path, inner path) for corners
        "topleft": (f"M0,{r} A{r},{r} 0 0 1 {r},0 L{r},{r} Z", f"M1,{r} A{k},{k} 0 0 1 {r},1 L{r},{r} Z"),
        "topright": (f"M0,0 A{r},{r} 0 0 1 {r},{r} L0,{r} Z", f"M0,1 A{k},{k} 0 0 1 {k},{r} L0,{r} Z"),
        "bottomright": (f"M{r},0 A{r},{r} 0 0 1 0,{r} L0,0 Z", f"M{k},0 A{k},{k} 0 0 1 0,{k} L0,0 Z"),
        "bottomleft": (f"M{r},{r} A{r},{r} 0 0 1 0,0 L{r},0 Z", f"M{r},{k} A{k},{k} 0 0 1 1,0 L{r},0 Z"),
    }
    rects = {  # pos -> (ring rect, fill rect) for edges and center, as x,y,w,h
        "top": ((0, 0, r, 1), (0, 1, r, r - 1)),
        "bottom": ((0, k, r, 1), (0, 0, r, r - 1)),
        "left": ((0, 0, 1, r), (1, 0, r - 1, r)),
        "right": ((k, 0, 1, r), (0, 0, r - 1, r)),
        "center": (None, (0, 0, r, r)),
    }
    if mask:
        outer = shapes[pos][0] if pos in shapes else f"M0,0 H{r} V{r} H0 Z"
        return f'<path d="{outer}" fill="#000000"/>'
    hop = hair_op_top if pos in ("topleft", "top", "topright") else hair_op
    out = []
    if pos in shapes:
        outer, inner = shapes[pos]
        out.append(f'<path d="{outer} {inner}" fill-rule="evenodd" fill="{HAIRLINE}" fill-opacity="{hop}"/>')
        out.append(f'<path d="{inner}" fill="{fill}" fill-opacity="{fill_op}"/>')
    else:
        ring, body = rects[pos]
        if ring:
            x, y, w, h = ring
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{HAIRLINE}" fill-opacity="{hop}"/>')
        x, y, w, h = body
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" fill-opacity="{fill_op}"/>')
    return "".join(out)


def frame(prefix: str, ox: int, oy: int, r: int, **kw) -> str:
    cells = []
    for i, pos in enumerate(POSITIONS):
        x, y = ox + (i % 3) * r, oy + (i // 3) * r
        cells.append(f'  <g id="{prefix}{pos}" transform="translate({x},{y})">{tile(pos, r, **kw)}</g>')
    return "\n".join(cells)


def hints(prefix: str, ox: int, oy: int, m: tuple[int, int, int, int]) -> str:
    top, bottom, left, right = m
    rows = [("top", 4, top), ("bottom", 4, bottom), ("left", left, 4), ("right", right, 4)]
    out = []
    for i, (name, w, h) in enumerate(rows):
        out.append(f'  <rect id="{prefix}hint-{name}-margin" x="{ox + i * 24}" y="{oy}" width="{max(w, 1)}" height="{max(h, 1)}" fill="#000000" fill-opacity="0"/>')
    return "\n".join(out)


def svg(r: int, margins: tuple[int, int, int, int], fill_op: float, hair_top: float, hair: float, opaque: bool = False, floating: bool = False) -> str:
    """One theme SVG. Layout (rows of 3r px): plain frame, mask frame, then the same two with `floating-`."""
    g = 3 * r
    kw = dict(fill=SURFACE, fill_op=fill_op, hair_op_top=hair_top, hair_op=hair, mask=False)
    mk = dict(kw, mask=True)
    parts = ["  <!-- frame -->", frame("", 0, 0, r, **kw)]
    rows = 1
    if not opaque:
        parts += ["  <!-- blur mask: black, same silhouette -->", frame("mask-", g + 8, 0, r, **mk)]
    if floating:
        parts += ["  <!-- floating panel variant -->", frame("floating-", 0, g + 8, r, **kw)]
        if not opaque:
            parts += [frame("floating-mask-", g + 8, g + 8, r, **mk)]
        rows = 2
    parts += ["  <!-- content margins -->", hints("", 0, rows * (g + 8), margins)]
    if floating:
        parts += [hints("floating-", 0, rows * (g + 8) + 16, margins)]
    w, h = 2 * g + 8, rows * (g + 8) + 40
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">\n'
            "  <title>NIGHTMARE OS Nightmare Glass (generated by desktop/tools/gen_glass_theme.py)</title>\n" + "\n".join(parts) + "\n</svg>\n")


# name -> (tile radius, margins top/bottom/left/right, floating frame?)
FILES = {
    "widgets/panel-background.svg": (24, (6, 6, 14, 14), True),   # pill: 24px radius = half of a 48px panel
    "widgets/background.svg": (16, (10, 10, 12, 12), False),
    "dialogs/background.svg": (20, (14, 14, 14, 14), False),      # start menu and popups: 20px radius
    "widgets/tooltip.svg": (10, (6, 6, 10, 10), False),
}


def colors() -> str:
    """Theme colors = the Nightmare color scheme without the ColorEffects/General/WM sections (see Plasma docs)."""
    text, keep = plasma.color_scheme(), []
    for block in text.strip().split("\n\n"):
        if block.startswith("[Colors:") :
            keep.append(block)
    return "\n\n".join(keep) + "\n"


def main() -> None:
    variants = {"": (0.62, 0.22, 0.22, False), "translucent/": (0.62, 0.22, 0.22, False), "opaque/": (1.0, 0.18, 0.18, True)}
    for vdir, (fill_op, ht, hn, opaque) in variants.items():
        for name, (r, margins, floating) in FILES.items():
            path = OUT / (vdir + name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(svg(r, margins, fill_op, ht, hn, opaque, floating), encoding="utf-8")
    meta = {
        "KPlugin": {
            "Id": "NightmareGlass",
            "Name": "Nightmare Glass",
            "Description": "NIGHTMARE OS Plasma style: dark translucent glass, hairline borders, rounded panels (blur behind via KWin)",
            "Category": "Plasma Theme",
            "Authors": [{"Name": "Nightmare OS Project"}],
            "License": "GPL-3.0-or-later",
            "Version": "0.1.0-dev",
            "EnabledByDefault": True,
        },
        "KPackageStructure": "Plasma/Theme",
        "X-Plasma-API": "5.0",
    }
    (OUT / "metadata.json").write_text(json.dumps(meta, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    (OUT / "colors").write_text(colors(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
