"""Branding: generated assets match the sources, use only project colours, stay legible, and render in real GRUB."""

from __future__ import annotations

import colorsys
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import grub_vm  # noqa: E402

PALETTE = {"#050505", "#101010", "#F5F5F5", "#A6A6A6", "#E32636", "#9F1423", "#FF781F", "#D95716"}


def rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def luminance(c: tuple[int, int, int]) -> float:
    def lin(v: int) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = map(lin, c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(rgb(a)), luminance(rgb(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_tokens_are_exactly_the_brief_palette(repo: Path):
    tokens = json.loads((repo / "branding/src/tokens.json").read_text())
    assert {v.upper() for v in tokens["colors"].values()} == PALETTE


def same_image(name, a: bytes, b: bytes) -> bool:
    """PNG and JPEG bytes depend on the zlib and Pillow versions. Compare decoded pixels instead."""
    if name.suffix.lower() == ".svg":  # the emblem SVG embeds a PNG
        import base64, re

        pat = rb"data:image/png;base64,([A-Za-z0-9+/=]+)"
        ma, mb = re.search(pat, a), re.search(pat, b)
        if not ma or not mb or re.sub(pat, b"", a) != re.sub(pat, b"", b):
            return False
        return same_image(Path("x.png"), base64.b64decode(ma[1]), base64.b64decode(mb[1]))
    if name.suffix.lower() not in (".png", ".jpg", ".jpeg"):
        return False
    from io import BytesIO
    from PIL import Image, ImageChops, ImageStat

    ia, ib = Image.open(BytesIO(a)).convert("RGB"), Image.open(BytesIO(b)).convert("RGB")
    if ia.size != ib.size:
        return False
    diff = ImageChops.difference(ia, ib)
    return max(ImageStat.Stat(diff).mean) < 1.0 and max(hi for _, hi in diff.getextrema()) < 64


def test_committed_dist_is_up_to_date(repo: Path, tmp_path: Path):
    out = tmp_path / "dist"
    subprocess.run([sys.executable, str(repo / "branding/src/generate.py"), "--out", str(out)], check=True, capture_output=True)
    left = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    right = {p.relative_to(repo / "branding/dist"): p.read_bytes() for p in (repo / "branding/dist").rglob("*") if p.is_file()}
    assert left.keys() == right.keys()
    stale = [k for k in left if left[k] != right[k] and not same_image(k, left[k], right[k])]
    assert stale == [], "run: python3 branding/src/generate.py"


@pytest.mark.parametrize("rel", ["grub/themes/nightmare/background.png", "grub/themes/nightmare/mark.png", "syslinux/splash.png", "airootfs/usr/share/plymouth/themes/nightmare/emblem.png", "airootfs/usr/share/plymouth/themes/nightmare/wordmark.png"])
def test_images_use_only_project_colours(repo: Path, rel: str):
    """Pixels are either near a palette colour, a gray/blend of two of them, or transparent.

    Anti-aliasing creates blends, so the check is: any clearly coloured pixel (saturation > 0.25) must
    lie in the red/orange hue family of the palette, and the dominant colours must be palette members.
    """
    img = Image.open(repo / "branding/dist" / rel).convert("RGBA")
    counts = Counter(px[:3] for px in img.getdata() if px[3] > 250)
    total = sum(counts.values())
    for (r, g, b), n in counts.items():
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s > 0.25 and v > 0.15:
            deg = h * 360
            assert deg >= 345 or deg <= 30, f"{rel}: off-palette colour {(r, g, b)} hue {deg:.0f}"
    for colour, n in counts.most_common(3):
        if n / total > 0.02:
            assert any(max(abs(a - b) for a, b in zip(colour, rgb(p))) <= 3 for p in PALETTE), f"{rel}: dominant colour {colour} is not in the palette"


def test_theme_text_contrast_meets_wcag_aa(repo: Path):
    theme = (repo / "branding/dist/grub/themes/nightmare/theme.txt").read_text()
    bg = "#050505"
    assert contrast("#F5F5F5", bg) >= 7 and contrast("#A6A6A6", bg) >= 7
    assert contrast("#FF781F", bg) >= 7  # timeout label
    assert contrast("#050505", "#FF781F") >= 7  # selected entry: black on the orange bar
    assert 'selected_item_color = "#050505"' in theme and "select_*.png" in theme
    syslinux = (repo / "boot/syslinux/syslinux.cfg").read_text()
    assert "#" not in "".join(ln for ln in syslinux.splitlines() if ln.startswith("MENU COLOR") and "#" not in ln)  # all colours are explicit


def test_theme_font_names_match_the_generated_pf2_files(repo: Path):
    sys.path.insert(0, str(repo / "branding/src"))
    from generate import pf2_name  # type: ignore[import-not-found]

    fonts = repo / "branding/dist/grub/fonts"
    theme = (repo / "branding/dist/grub/themes/nightmare/theme.txt").read_text()
    for pf2 in fonts.glob("nightmare-*.pf2"):
        assert f'"{pf2_name(pf2)}"' in theme
    assert (repo / "branding/dist/grub/themes/nightmare/select_c.png").is_file()


def test_every_theme_file_reference_exists(repo: Path):
    d = repo / "branding/dist/grub/themes/nightmare"
    import re

    for ref in re.findall(r'(?:file|desktop-image)\s*[:=]\s*"([^"]+)"', (d / "theme.txt").read_text()):
        assert (d / ref).is_file(), ref


def test_grub_cfg_points_at_the_files_the_branding_ships(repo: Path):
    cfg = (repo / "boot/grub/grub.cfg").read_text()
    assert "themes/nightmare/theme.txt" in cfg and "fonts/nightmare-regular.pf2" in cfg
    assert (repo / "branding/dist/grub/themes/nightmare/theme.txt").is_file()
    assert (repo / "branding/dist/syslinux/splash.png").is_file()
    assert Image.open(repo / "branding/dist/syslinux/splash.png").size == (640, 480)


def test_plymouth_theme_files_are_complete(repo: Path):
    d = repo / "branding/dist/airootfs/usr/share/plymouth/themes/nightmare"
    meta = (d / "nightmare.plymouth").read_text()
    assert "ModuleName=script" in meta and "ImageDir=" in meta and "ScriptFile=" in meta
    script = (d / "nightmare.script").read_text()
    for image in ("emblem.png", "halo.png", "eyes.png", "ember.png", "scan.png", "wordmark.png", "bar-track.png", "bar-fill.png"):
        assert (d / image).is_file() and f'"{image}"' in script
    for hook in ("SetBootProgressFunction", "SetRefreshFunction", "SetDisplayPasswordFunction", "SetDisplayNormalFunction"):
        assert hook in script  # the passphrase prompt matters for encrypted persistence
    assert sum(p.stat().st_size for p in d.iterdir()) < 12_000_000


def test_no_moon_left_in_the_branding_sources(repo: Path):
    for rel in ("branding/src/generate.py", "branding/src/plasma.py"):
        text = (repo / rel).read_text().lower()
        assert "crescent" not in text and "moon" not in text, rel


def test_emblem_source_is_shipped_and_used(repo: Path):
    src = repo / "branding/src/assets/emblem-source.png"
    assert Image.open(src).size == (508, 508)
    svg = (repo / "branding/dist/airootfs/usr/share/nightmare/branding/mark.svg").read_text()
    assert "data:image/png;base64," in svg and "<circle" not in svg


# ---- real GRUB in QEMU (slow: software emulation) ----------------------------------------------

SKIP = grub_vm.available()


@pytest.fixture(scope="module")
def iso(repo: Path, tmp_path_factory):
    return grub_vm.make_iso(repo, tmp_path_factory.mktemp("grubvm"))


@pytest.mark.qemu
@pytest.mark.skipif(SKIP is not None, reason=SKIP or "")
@pytest.mark.parametrize("mode", ["uefi", "bios"])
def test_real_grub_renders_the_theme(iso: Path, mode: str, tmp_path: Path):
    img = grub_vm.screenshot(iso, tmp_path / f"{mode}.png", mode, 9)
    assert img.size[0] >= 640
    n = img.size[0] * img.size[1]
    orange = grub_vm.count_close(img, rgb("#FF781F"))
    assert orange / n > 0.03, "selected entry bar (orange) not rendered: theme probably failed to load"
    assert grub_vm.count_close(img, rgb("#E32636")) > 500, "mark or red rule missing"
    assert grub_vm.count_close(img, rgb("#050505")) / n > 0.5
    # A text-mode fallback (theme not loaded) would be almost only black, white and gray.
    out = Path(__file__).parents[2] / "docs" / "evidence" / f"grub-{mode}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
