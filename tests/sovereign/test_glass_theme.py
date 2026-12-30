"""Nightmare Glass: static checks on the Plasma theme, layout script and glass launcher.

Nothing here loads Qt or Plasma. The QML, the layout script and the theme SVGs were never loaded in a real
Plasma session; these tests only check text, XML and JSON.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

PALETTE = {"#050505", "#101010", "#F5F5F5", "#A6A6A6", "#E32636", "#9F1423", "#FF781F", "#D95716"}
FRAME = ["topleft", "top", "topright", "left", "center", "right", "bottomleft", "bottom", "bottomright"]
THEME_FILES = ["widgets/panel-background.svg", "widgets/background.svg", "dialogs/background.svg"]


@pytest.fixture()
def share(repo) -> Path:
    return repo / "desktop/airootfs/usr/share"


@pytest.fixture()
def theme(share) -> Path:
    return share / "plasma/desktoptheme/NightmareGlass"


@pytest.fixture()
def ui(share) -> Path:
    return share / "plasma/plasmoids/org.nightmare.launcher/contents/ui"


def ids(path: Path) -> set[str]:
    return {e.get("id") for e in ET.parse(path).iter() if e.get("id")}


def test_theme_metadata_is_valid(theme):
    meta = json.loads((theme / "metadata.json").read_text())
    assert meta["KPlugin"]["Id"] == "NightmareGlass" == theme.name
    assert meta["KPackageStructure"] == "Plasma/Theme"


@pytest.mark.parametrize("variant", ["", "translucent/", "opaque/"])
@pytest.mark.parametrize("name", THEME_FILES)
def test_theme_svgs_parse_and_have_frame_ids(theme, variant, name):
    found = ids(theme / (variant + name))
    for pos in FRAME:
        assert pos in found, f"{variant}{name}: missing {pos}"
    for hint in ("top", "bottom", "left", "right"):
        assert f"hint-{hint}-margin" in found
    if variant != "opaque/":
        for pos in FRAME:
            assert f"mask-{pos}" in found, f"{variant}{name}: missing mask-{pos}"


@pytest.mark.parametrize("variant", ["", "translucent/", "opaque/"])
def test_panel_svg_has_floating_frame(theme, variant):
    found = ids(theme / variant / "widgets/panel-background.svg")
    assert {"floating-center", "floating-hint-top-margin", "floating-hint-left-margin"} <= found


def test_theme_svgs_use_palette_only_and_are_translucent(theme):
    for variant, translucent in (("translucent/", True), ("opaque/", False)):
        text = (theme / variant / "widgets/panel-background.svg").read_text()
        for h in set(re.findall(r"#[0-9A-Fa-f]{6}\b", text)):
            assert h.upper() in PALETTE | {"#000000"}, h
        assert ('fill-opacity="0.62"' in text) == translucent


def test_theme_colors_file_has_core_sections(theme):
    text = (theme / "colors").read_text()
    for sec in ("Window", "View", "Button", "Selection", "Tooltip"):
        assert f"[Colors:{sec}]" in text


def test_layout_has_two_floating_panels(share):
    js = (share / "plasma/look-and-feel/org.nightmare.desktop/contents/layouts/org.kde.plasma.desktop-layout.js").read_text()
    assert js.count("new Panel()") == 2
    assert js.count(".floating = true") == 2
    for needle in ('alignment = "center"', 'alignment = "right"', 'lengthMode = "fit"', "org.nightmare.launcher",
                   "org.kde.plasma.icontasks", "org.kde.plasma.systemtray", "org.kde.plasma.digitalclock",
                   "org.kde.konsole.desktop", "org.kde.dolphin.desktop", "nightmare-store.desktop",
                   "org.kde.falkon.desktop", "nightmare-owner.desktop", 'wallpaperPlugin = "org.kde.slideshow"'):
        assert needle in js, needle
    for ident in ("NightmareRonin", "NightmareTrinity", "NightmareWolf"):
        assert f"/usr/share/wallpapers/{ident}" in js
        assert (share / "wallpapers" / ident / "contents/images/1920x1080.jpg").is_file(), ident


def test_look_and_feel_defaults_select_glass_theme(share, repo):
    d = (share / "plasma/look-and-feel/org.nightmare.desktop/contents/defaults").read_text()
    assert "[plasmarc][Theme]\nname=NightmareGlass" in d
    assert "name=NightmareGlass" in (repo / "desktop/airootfs/etc/skel/.config/plasmarc").read_text()


def test_launcher_keeps_desktop_id_regex_and_builds_no_shell_from_input(ui):
    qml = (ui / "main.qml").read_text()
    assert r"/^[A-Za-z0-9._+-]+\.desktop$/.test(appId)" in qml
    # every runner command is a fixed string; the only concatenation is the validated id
    assert len(re.findall(r'connectSource\("[^"]*"\s*\+', qml)) == 2  # launch id, session action (allow-listed)
    assert '["lock", "logout", "reboot", "poweroff", "suspend"].indexOf(action) < 0' in qml
    assert "query" not in "".join(re.findall(r"connectSource\([^)]*\)", qml))


def test_launcher_qml_imports_and_ids(ui):
    allowed = {"QtQuick", "QtQuick.Controls as QQC2", "QtQuick.Layouts", "org.kde.plasma.plasmoid",
               "org.kde.plasma.plasma5support as P5Support", "org.kde.kirigami as Kirigami"}
    for f in ui.glob("*.qml"):
        text = f.read_text()
        assert set(re.findall(r"^import (.+)$", text, re.M)) <= allowed, f.name
        assert not re.search(r"org\.kde\.plasma\.(core|components|extras)\b|QtGraphicalEffects|Qt5Compat", text), f.name
        assert text.count("{") == text.count("}"), f.name
        found = re.findall(r"^\s*id:\s*(\w+)", text, re.M)
        assert len(found) == len(set(found)), f"duplicate ids in {f.name}"


def test_launcher_has_keyboard_and_accessible_names(ui):
    qml = (ui / "main.qml").read_text()
    assert qml.count("Keys.onEscapePressed") >= 2
    assert "Keys.onReturnPressed" in qml and "Keys.onDownPressed" in qml
    assert qml.count("Accessible.name") >= 8
    for t in ("AppTile.qml", "AppRow.qml"):
        assert "Accessible.name" in (ui / t).read_text()
    assert "nightmare-emblem" in qml and "moon" not in qml.lower()


def test_emblem_icon_is_valid_svg_without_moon(share):
    p = share / "icons/hicolor/scalable/apps/nightmare-emblem.svg"
    ET.parse(p)
    assert "moon" not in p.read_text().lower()
    meta = json.loads((share / "plasma/plasmoids/org.nightmare.launcher/metadata.json").read_text())
    assert meta["KPlugin"]["Icon"] == "nightmare-emblem"


def test_generated_theme_is_up_to_date(repo, theme, tmp_path):
    """desktop/tools/gen_glass_theme.py is the source of the committed theme files."""
    import subprocess
    import sys
    before = {p: p.read_bytes() for p in theme.rglob("*") if p.is_file()}
    subprocess.run([sys.executable, "desktop/tools/gen_glass_theme.py"], cwd=repo, check=True, capture_output=True)
    after = {p: p.read_bytes() for p in theme.rglob("*") if p.is_file()}
    assert before == after


def test_mockup_images_exist(repo):
    from PIL import Image
    for n in ("glass-desktop-mockup.png", "glass-startmenu-mockup.png"):
        assert Image.open(repo / "docs/evidence" / n).size == (1920, 1080)


def test_whoami_reads_only_a_valid_nightmare_id(tmp_path):
    from nightmare_desktop import apps
    assert apps.whoami(tmp_path, "ana") == {"user": "ana", "nightmare_id": ""}
    (tmp_path / ".config/nightmare").mkdir(parents=True)
    (tmp_path / ".config/nightmare/id").write_text("NM-7K2Q-9XD4-M0TB\n")
    assert apps.whoami(tmp_path, "ana")["nightmare_id"] == "NM-7K2Q-9XD4-M0TB"
    (tmp_path / ".config/nightmare/id").write_text("<script>; rm -rf /")
    assert apps.whoami(tmp_path, "ana")["nightmare_id"] == ""
