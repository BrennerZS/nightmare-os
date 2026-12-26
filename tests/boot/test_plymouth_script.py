"""Static checks of the Plymouth script. Plymouth is NOT run here: these only catch typos and missing files."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

THEME = "branding/dist/airootfs/usr/share/plymouth/themes/nightmare"
ALLOWED_CALLS = {
    "Window": {"SetBackgroundTopColor", "SetBackgroundBottomColor", "GetWidth", "GetHeight"},
    "Plymouth": {"SetRefreshFunction", "SetBootProgressFunction", "SetDisplayPasswordFunction", "SetDisplayNormalFunction", "SetMessageFunction"},
    "Math": {"Int", "Sin", "Cos", "Sqrt"},
    "Image": {"Text"},
}


@pytest.fixture(scope="module")
def script(repo: Path) -> str:
    return (repo / THEME / "nightmare.script").read_text()


def code(script: str) -> str:
    return "\n".join(line.split("#", 1)[0] for line in script.splitlines())


def test_every_image_the_script_loads_exists(repo: Path, script: str):
    names = re.findall(r'Image\("([^"]+)"\)', code(script))
    assert names, "script loads no images"
    for n in names:
        assert (repo / THEME / n).is_file(), n


def test_every_shipped_png_is_used_by_the_script(repo: Path, script: str):
    used = set(re.findall(r'Image\("([^"]+)"\)', code(script)))
    shipped = {p.name for p in (repo / THEME).glob("*.png")}
    assert shipped == used


def test_every_image_name_used_in_a_sprite_or_scale_is_defined(script: str):
    src = code(script)
    defined = set(re.findall(r"^\s*(\w+)\s*=\s*(?:Image\(|\w+\.Scale\()", src, re.M))
    defined |= set(re.findall(r"^\s*(\w+)\s*=\s*Image\.", src, re.M))
    used = set(re.findall(r"Sprite\((\w+)\)", src)) | set(re.findall(r"(\w+)\.Scale\(", src)) | set(re.findall(r"SetImage\((\w+)\)", src))
    assert used - defined == set(), f"images used but never defined: {used - defined}"


def test_sprite_variables_are_defined_before_use(script: str):
    src = code(script)
    defined = set(re.findall(r"^\s*(spr_\w+)(?:\[\w+\])?\s*=\s*Sprite\(", src, re.M))
    used = set(re.findall(r"\b(spr_\w+)(?:\[\w+\])?\.Set", src))
    assert used - defined == set()


def test_only_documented_api_is_called(script: str):
    for obj, meth in re.findall(r"\b(Window|Plymouth|Math|Image)\.(\w+)\(", code(script)):
        assert meth in ALLOWED_CALLS[obj], f"{obj}.{meth} is not in the allowed API list"
    sprite_methods = set(re.findall(r"\bspr\w*(?:\[\w+\])?\.(\w+)\(", code(script))) | set(re.findall(r"\b(?:prompt|bullets|message)\.sprite\.(\w+)\(", code(script)))
    assert sprite_methods <= {"SetX", "SetY", "SetZ", "SetOpacity", "SetImage"}, sprite_methods
    image_methods = set(re.findall(r"\bimg_\w+\.(\w+)\(", code(script)))
    assert image_methods <= {"GetWidth", "GetHeight", "Scale"}, image_methods


def test_brackets_and_braces_balance(script: str):
    src = re.sub(r'"[^"]*"', '""', code(script))
    for a, b in ("()", "{}", "[]"):
        assert src.count(a) == src.count(b), (a, b)


def test_called_script_functions_are_defined(script: str):
    src = code(script)
    defined = set(re.findall(r"\bfun\s+(\w+)\s*\(", src))
    registered = re.findall(r"Plymouth\.Set\w+Function\((\w+)\)", src)
    assert set(registered) <= defined
    for helper in ("ramp", "rand01", "clamp01"):
        assert helper in defined


def test_plymouth_metadata_paths_match_the_install_dir(repo: Path):
    meta = (repo / THEME / "nightmare.plymouth").read_text()
    assert "ImageDir=/usr/share/plymouth/themes/nightmare" in meta
    assert "ScriptFile=/usr/share/plymouth/themes/nightmare/nightmare.script" in meta
    assert "Name=Nightmare" in meta
