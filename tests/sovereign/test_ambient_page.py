"""The ambient desktop page: palette-only colours and effect rules identical to wallpaper.py."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from nightmare_shell import wallpaper

PAGE = Path(__file__).resolve().parents[2] / "shell" / "web" / "ambient.html"
PALETTE = {"#050505", "#101010", "#f5f5f5", "#a6a6a6", "#e32636", "#9f1423", "#ff781f", "#d95716"}
RGB = {(5, 5, 5), (16, 16, 16), (245, 245, 245), (166, 166, 166), (227, 38, 54), (159, 20, 35), (255, 120, 31), (217, 87, 22)}


def test_page_uses_only_palette_colours():
    text = PAGE.read_text()
    assert {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", text)} <= PALETTE
    for r, g, b in re.findall(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", text):
        assert (int(r), int(g), int(b)) in RGB, (r, g, b)


def test_page_has_no_network_or_external_resources():
    text = PAGE.read_text()
    assert not re.search(r"https?://|fetch\(|XMLHttpRequest|WebSocket|<script[^>]+src=|<link", text)


def test_js_effect_rules_match_python():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.goto(PAGE.as_uri())
        for profile in wallpaper.PROFILES:
            for inten in range(4):
                for reduced in (False, True):
                    js = page.evaluate("([p,i,r])=>effects(p,i,r)", [profile, inten, reduced])
                    py = wallpaper.effective_effects(profile, inten, reduced)
                    assert (js["animated"], js["parallax"], js["particles"], js["rain"], js["ms"]) == (py.animated, py.parallax, py.particles, py.rain, py.transition_ms), (profile, inten, reduced)
        b.close()
