"""Nightmare Shell web preview: generated, palette-only, geometry identical to windows.py, behaviour in a real browser."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from nightmare_shell import wallpaper, windows
from nightmare_shell.windows import Rect

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "shell" / "web" / "desktop.html"
PALETTE = {"#050505", "#101010", "#f5f5f5", "#a6a6a6", "#e32636", "#9f1423", "#ff781f", "#d95716"}
RGB = {(5, 5, 5), (16, 16, 16), (245, 245, 245), (166, 166, 166), (227, 38, 54), (159, 20, 35), (255, 120, 31), (217, 87, 22)}
sync = pytest.importorskip("playwright.sync_api")


def test_generated_page_is_current():
    sys.path.insert(0, str(REPO / "scripts"))
    import gen_console

    assert PAGE.read_text(encoding="utf-8") == gen_console.render("desktop"), "run scripts/gen_console.py"


def test_palette_only_and_offline():
    text = PAGE.read_text(encoding="utf-8")
    assert {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", text)} <= PALETTE
    for r, g, b in re.findall(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", text):
        assert (int(r), int(g), int(b)) in RGB
    assert not re.search(r"https?://|fetch\(|XMLHttpRequest|WebSocket|<script[^>]+src=|<link|@import|eval\(|new Function", text)


@pytest.fixture(scope="module")
def browser():
    with sync.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser):
    pg = browser.new_page(viewport={"width": 1280, "height": 760})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" else None)
    pg.goto(PAGE.as_uri())
    pg.wait_for_selector("#panel")
    yield pg
    assert not pg.errors, pg.errors
    pg.close()


def open_app(pg, query):
    pg.click("#launchBtn")
    pg.fill("#lq", query)
    pg.keyboard.press("Enter")
    pg.wait_for_selector(".win.active")
    pg.wait_for_timeout(150)


def test_geometry_matches_python(page):
    area = Rect(0, 0, 1001, 603)
    for where in windows.SNAPS:
        js = page.evaluate("([a,w])=>snapRect(a,w)", [{"x": 0, "y": 0, "w": 1001, "h": 603}, where])
        py = windows.snap(area, where)
        assert (js["x"], js["y"], js["w"], js["h"]) == (py.x, py.y, py.w, py.h), where
    a = {"x": 0, "y": 0, "w": 1000, "h": 600}
    for px, py_ in [(3, 300), (999, 2), (500, 1), (500, 300), (2, 598), (998, 598), (500, 599)]:
        assert page.evaluate("([a,x,y])=>snapZone(a,x,y)", [a, px, py_]) == windows.snap_zone(Rect(0, 0, 1000, 600), px, py_), (px, py_)


def test_effect_rules_match_python(page):
    for profile in wallpaper.PROFILES:
        for i in range(4):
            for red in (False, True):
                js = page.evaluate("([p,i,r])=>effects(p,i,r)", [profile, i, red])
                py = wallpaper.effective_effects(profile, i, red)
                assert (js["animated"], js["parallax"], js["particles"], js["rain"], js["ms"]) == (py.animated, py.parallax, py.particles, py.rain, py.transition_ms)


def test_launcher_search_and_empty_state(page):
    page.click("#launchBtn")
    page.fill("#lq", "zzzz")
    assert "Nenhum aplicativo encontrado" in page.inner_text("#lres")
    page.fill("#lq", "mód")
    assert "Módulos" in page.inner_text("#lres")
    page.keyboard.press("Escape")
    assert page.is_hidden("#launcher")


def test_terminal_uses_real_data_and_is_safe(page):
    open_app(page, "term")
    page.keyboard.type("roles")
    page.keyboard.press("Enter")
    for cmd in ("constructor", "__proto__", "toString"):
        page.keyboard.type(cmd)
        page.keyboard.press("Enter")
    out = page.inner_text(".term pre")
    assert "nm-owner" in out and "nm-auditor" in out
    assert out.count("comando não encontrado") == 3
    page.keyboard.type("cat /home/secret/LEIA-ME.txt")
    page.keyboard.press("Enter")
    assert "Nenhum arquivo real" in page.inner_text(".term pre")


def test_drag_to_edge_snaps_and_titlebar_double_click_maximizes(page):
    open_app(page, "term")
    box = page.locator(".win.active .tb").bounding_box()
    page.mouse.move(box["x"] + 120, box["y"] + 10)
    page.mouse.down()
    page.mouse.move(2, 300, steps=6)
    assert page.is_visible("#snapprev")
    page.mouse.up()
    page.wait_for_timeout(350)
    g = page.evaluate("(()=>{const e=document.querySelector('.win.active'),w=document.querySelector('#work');return [e.offsetLeft,e.offsetWidth,e.offsetHeight,w.clientWidth,w.clientHeight]})()")
    assert g[0] == 0 and g[1] == g[3] // 2 and g[2] == g[4]
    page.dblclick(".win.active .tb .ttl")
    page.wait_for_timeout(350)
    assert page.evaluate("document.querySelector('.win.active').offsetWidth") == g[3]


def test_resize_minimize_restore_close(page):
    open_app(page, "mód")
    w0 = page.evaluate("document.querySelector('.win.active').offsetWidth")
    h = page.locator(".win.active .rz.br").bounding_box()
    page.mouse.move(h["x"] + 5, h["y"] + 5)
    page.mouse.down()
    page.mouse.move(h["x"] + 105, h["y"] + 65, steps=4)
    page.mouse.up()
    assert page.evaluate("document.querySelector('.win.active').offsetWidth") == w0 + 100
    page.click(".win.active .mn")
    assert page.locator(".win:visible").count() == 0
    page.click(".task")
    assert page.locator(".win:visible").count() == 1
    page.click(".win.active .x")
    assert page.locator(".win").count() == 0 and page.locator(".task").count() == 0


def test_files_create_rename_delete_and_editor(page):
    open_app(page, "arq")
    page.click(".win.active [data-a=mkfile]")
    page.fill("#aI", "nota.txt")
    page.click("#aOk")
    page.click("text=nota.txt")
    page.dblclick("text=nota.txt")
    page.wait_for_selector("textarea[aria-label=Conteúdo]")
    page.fill("textarea[aria-label=Conteúdo]", "ola")
    page.click(".win.active .pri")
    assert "Salvo na memória do preview" in page.evaluate("NOTES[0].text")
    assert page.evaluate("node('/home/secret/nota.txt').d") == "ola"
    page.locator(".task", has_text="Arquivos").click()
    page.click("text=nota.txt")
    page.click("[data-a=ren]")
    page.fill("#aI", "../x")
    page.click("#aOk")
    assert "Nome inválido" in page.evaluate("NOTES[0].text")
    page.click("[data-a=del]")
    page.click("#aOk")
    assert page.evaluate("node('/home/secret/nota.txt')") is None


def test_workspaces_isolate_windows(page):
    open_app(page, "term")
    page.keyboard.press("Control+Alt+ArrowRight")
    assert page.locator(".win:visible").count() == 0 and page.locator(".task").count() == 0
    open_app(page, "mód")
    assert page.locator(".win:visible").count() == 1
    page.click("[data-ws='0']")
    assert page.locator(".win:visible").count() == 1 and "Terminal" in page.inner_text("#tasks")


def test_settings_apply_live_and_persist(page):
    open_app(page, "config")
    page.click("[data-t='1']")
    page.select_option("#sPan", "left")
    assert page.evaluate("document.body.dataset.panel") == "left"
    page.select_option("#sSize", "l")
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--panel')") == "60px"
    page.click("[data-t='0']")
    page.select_option("#sAcc", "orange")
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent')") == "#FF781F"
    assert page.evaluate("JSON.parse(localStorage.getItem('nm-shell')).panel") == "left"
    page.click("#qsBtn")
    page.check("#qLow")
    assert page.evaluate("curFx().animated") is False
    assert "baixo recurso ligado" in page.evaluate("NOTES[0].text")


def test_notifications_only_from_real_actions(page):
    assert page.evaluate("NOTES.length") == 1  # the start-up notice
    page.click("#ncBtn")
    page.click("#ncClear")
    assert "nada é inventado" in page.inner_text("#nc")


def test_phone_viewport_maximizes_windows_without_overflow(browser):
    pg = browser.new_page(viewport={"width": 390, "height": 780}, has_touch=True)
    pg.goto(PAGE.as_uri())
    open_app(pg, "term")
    sizes = pg.evaluate("(()=>{const e=document.querySelector('.win'),w=document.querySelector('#work');return [e.offsetWidth,w.clientWidth,e.offsetHeight,w.clientHeight]})()")
    assert sizes[0] == sizes[1] and sizes[2] == sizes[3]
    assert not pg.evaluate("document.documentElement.scrollWidth>innerWidth")
    pg.close()
