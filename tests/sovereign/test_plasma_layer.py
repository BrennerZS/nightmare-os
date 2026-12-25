"""Plasma theming layer: files exist, palette only, contrast, dev-only notice, assembler wiring.

Nothing here runs Qt or Plasma. These tests check text and data only. The QML, the layout script
and the look-and-feel files are NOT loaded by a real Plasma in this suite.
"""

from __future__ import annotations

import configparser
import io
import json
import re
import subprocess
import sys

import pytest
from PIL import Image

from nightmare_build import profile as pf
from nightmare_build.config import load_config

sys.path.insert(0, "branding/src")
import plasma  # noqa: E402

PALETTE = {"#050505", "#101010", "#F5F5F5", "#A6A6A6", "#E32636", "#9F1423", "#FF781F", "#D95716"}


def lum(rgb):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def parse_scheme():
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read_string(plasma.color_scheme())
    return cp


def rgb(text):
    return tuple(int(v) for v in text.split(","))


def test_color_scheme_uses_only_palette_colors():
    cp = parse_scheme()
    allowed = {tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in PALETTE}
    for sec in cp.sections():
        for key, val in cp[sec].items():
            if re.fullmatch(r"\d+,\d+,\d+", val) and not sec.startswith("ColorEffects"):
                assert rgb(val) in allowed, f"{sec}/{key}={val} is not a palette color"


def test_color_scheme_contrast():
    cp = parse_scheme()
    for sec in ("Window", "View", "Button", "Header", "Tooltip"):
        assert ratio(rgb(cp[f"Colors:{sec}"]["ForegroundNormal"]), rgb(cp[f"Colors:{sec}"]["BackgroundNormal"])) >= 4.5, sec
    sel = cp["Colors:Selection"]
    assert ratio(rgb(sel["ForegroundNormal"]), rgb(sel["BackgroundNormal"])) >= 4.5


def test_konsole_files_exist_and_profile_points_to_scheme():
    f = plasma.files()
    assert any(k.endswith("konsole/Nightmare.colorscheme") for k in f)
    prof = next(v for k, v in f.items() if k.endswith("Nightmare.profile")).decode()
    assert "ColorScheme=Nightmare" in prof


def test_wallpaper_is_png_1080p_and_not_blue_or_purple():
    f = plasma.files()
    key = next(k for k in f if k.endswith(".png"))
    img = Image.open(io.BytesIO(f[key])).convert("RGB")
    assert img.size == (1920, 1080)
    px = list(img.resize((64, 36), Image.BOX).getdata())
    assert not any(b > r + 40 and b > g + 40 for r, g, b in px)
    meta = json.loads(next(v for k, v in f.items() if k.endswith("wallpapers/Nightmare/metadata.json")))
    assert meta["KPlugin"]["Id"] == "Nightmare"


def test_sddm_config_has_no_autologin_and_selects_theme(repo):
    text = (repo / "desktop/airootfs/etc/sddm.conf.d/10-nightmare.conf").read_text()
    assert "Current=nightmare" in text
    assert "[Autologin]" not in text and "User=" not in text


def test_committed_sddm_theme_conf_carries_no_credentials(repo):
    text = (repo / "desktop/airootfs/usr/share/sddm/themes/nightmare/theme.conf").read_text()
    assert re.search(r"^notice=\s*$", text, re.M)
    assert "Legion" not in text and "Secret" not in text


def test_layout_launches_owner_console_and_desktop_entry_exists(repo):
    base = repo / "desktop/airootfs/usr/share"
    layout = (base / "plasma/look-and-feel/org.nightmare.desktop/contents/layouts/org.kde.plasma.desktop-layout.js").read_text()
    assert "nightmare-owner.desktop" in layout
    entry = (base / "applications/nightmare-owner.desktop").read_text()
    assert "nightmare-owner" in entry and "Type=Application" in entry
    meta = json.loads((base / "plasma/look-and-feel/org.nightmare.desktop/metadata.json").read_text())
    assert meta["KPlugin"]["Id"] == "org.nightmare.desktop"


def test_skel_defaults_select_theme(repo):
    text = (repo / "desktop/airootfs/etc/skel/.config/kdeglobals").read_text()
    assert "LookAndFeelPackage=org.nightmare.desktop" in text and "ColorScheme=Nightmare" in text


def assemble(repo, tmp_path, name, env):
    cfg = load_config(env=env)
    return pf.assemble(repo, tmp_path / name, cfg, version="0.5.0-dev", date="20261224")


def test_dev_assembly_ships_plasma_layer_and_login_notice(repo, tmp_path):
    res = assemble(repo, tmp_path, "dev", {})
    out = res.out_dir
    assert "desktop-plasma" in load_config(env={}).tiers
    assert (out / "airootfs/usr/share/sddm/themes/nightmare/Main.qml").is_file()
    notice = (out / "airootfs/usr/share/sddm/themes/nightmare/theme.conf.user").read_text()
    assert "Legion" in notice and "remoto" in notice
    pk = (out / "packages.x86_64").read_text().split()
    assert "plasma-desktop" in pk and "sddm" in pk


def test_production_assembly_has_no_public_password_in_login_theme(repo, tmp_path):
    res = assemble(repo, tmp_path, "prod", {"NM_EDITION": "production", "NM_PRODUCTION_MODE": "wizard"})
    out = res.out_dir
    assert not (out / "airootfs/usr/share/sddm/themes/nightmare/theme.conf.user").exists()
    for p in (out / "airootfs/usr/share/sddm").rglob("*"):
        if p.is_file():
            assert "Legion" not in p.read_text(errors="ignore")


def test_image_finalize_enables_sddm_only_when_installed(repo):
    text = (repo / "core/airootfs/usr/lib/nightmare/image-finalize").read_text()
    assert "sddm.service" in text and "graphical.target" in text and "multi-user.target" in text
    subprocess.run(["bash", "-n", str(repo / "core/airootfs/usr/lib/nightmare/image-finalize")], check=True)


def test_committed_dist_has_plasma_files(repo):
    base = repo / "branding/dist/airootfs/usr/share"
    assert (base / "color-schemes/Nightmare.colors").is_file()
    assert (base / "wallpapers/Nightmare/metadata.json").is_file()


def test_wallpaper_has_three_resolutions_and_login_background():
    f = plasma.files()
    for rel, size in (("2560x1440.jpg", (2560, 1440)), ("3840x2160.jpg", (3840, 2160))):
        key = next(k for k in f if k.endswith(rel))
        assert Image.open(io.BytesIO(f[key])).size == size
    bg = Image.open(io.BytesIO(f["usr/share/sddm/themes/nightmare/background.jpg"]))
    assert bg.size == (1920, 1080)


def test_wallpaper_is_dark_enough_for_readable_icons():
    img = Image.open(io.BytesIO(plasma.wallpaper())).convert("L").resize((64, 36), Image.BOX)
    assert sum(img.tobytes()) / (64 * 36) < 70


def test_login_theme_uses_background_and_keeps_palette(repo):
    qml = (repo / "desktop/airootfs/usr/share/sddm/themes/nightmare/Main.qml").read_text()
    assert "background.jpg" in qml
    for h in set(re.findall(r"#[0-9A-Fa-f]{6}\b", qml)):
        assert h.upper() in PALETTE, h


def test_sddm_theme_does_not_import_sddm_components():
    """SddmComponents defines its own ComboBox/Button; importing it shadows QtQuick.Controls and
    the boot test showed 'Cannot assign to non-existent property currentIndex' (theme fell back)."""
    qml = open("desktop/airootfs/usr/share/sddm/themes/nightmare/Main.qml", encoding="utf-8").read()
    assert "SddmComponents" not in qml
