"""Owner Console preview page: generated from code, palette-only, accessible contrast, flow works in a real browser."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "shell" / "web" / "console.html"
PALETTE = {"#050505", "#101010", "#f5f5f5", "#a6a6a6", "#e32636", "#9f1423", "#ff781f", "#d95716"}
RGB = {(5, 5, 5), (16, 16, 16), (245, 245, 245), (166, 166, 166), (227, 38, 54), (159, 20, 35), (255, 120, 31), (217, 87, 22)}


def lum(h: str) -> float:
    c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_page_is_up_to_date_with_the_code():
    sys.path.insert(0, str(REPO / "scripts"))
    import gen_console

    assert PAGE.read_text(encoding="utf-8") == gen_console.render(), "run scripts/gen_console.py"


def test_embedded_facts_come_from_the_code():
    import json

    from nightmare_identity import rbac
    from nightmare_identity.modules import MODULES

    sys.path.insert(0, str(REPO / "scripts"))
    import gen_console

    d = gen_console.data()
    assert [r["name"] for r in d["roles"]] == [r.name for r in rbac.ROLES]
    assert {m["name"]: m["status"] for m in d["modules"]} == {m.name: m.status for m in MODULES}
    assert all(u["cpf"] in ("sem CPF", "***.***.***-00") for u in d["sample_users"])  # samples carry no real-looking CPF
    json.dumps(d)


def test_palette_only_and_offline():
    text = PAGE.read_text(encoding="utf-8")
    assert {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", text)} <= PALETTE
    for r, g, b in re.findall(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", text):
        assert (int(r), int(g), int(b)) in RGB
    assert not re.search(r"https?://|fetch\(|XMLHttpRequest|WebSocket|<script[^>]+src=|<link|@import", text)


@pytest.mark.parametrize("fg,bg,min_ratio", [("#F5F5F5", "#050505", 4.5), ("#F5F5F5", "#101010", 4.5), ("#A6A6A6", "#101010", 4.5), ("#A6A6A6", "#050505", 4.5), ("#FF781F", "#101010", 4.5), ("#E32636", "#050505", 3.0), ("#F5F5F5", "#9F1423", 4.5), ("#050505", "#D95716", 4.5), ("#050505", "#FF781F", 4.5)])
def test_text_contrast_pairs_used_by_the_page(fg, bg, min_ratio):
    assert ratio(fg, bg) >= min_ratio


def test_console_preview_is_not_shipped_in_the_image(repo):
    for layer in ("shell",):
        assert not (repo / layer / "airootfs" / "usr" / "share").exists() or not list((repo / layer / "airootfs").rglob("console*.html"))
    assert "PREVIEW" in PAGE.read_text(encoding="utf-8")


def test_full_flow_in_a_real_browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1100, "height": 760})
        errors: list[str] = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.goto(PAGE.as_uri())
        pg.keyboard.press("Enter")
        pg.wait_for_selector("#login:not([hidden])")
        assert pg.evaluate("document.activeElement.id") == "user"
        assert "Secret" in pg.inner_text("#devNotice") and "trocar a senha" in pg.inner_text("#devNotice")
        pg.select_option("#edition", "production")
        assert "Nenhuma credencial padrão" in pg.inner_text("#devNotice") and "Secret" not in pg.inner_text("#devNotice")
        pg.select_option("#edition", "dev")
        pg.fill("#user", "Secret"); pg.fill("#pass", "x"); pg.click("#loginForm button.primary")
        assert "incorretos" in pg.inner_text("#loginErr")
        pg.fill("#pass", "Legion"); pg.click("#loginForm button.primary")
        pg.wait_for_selector("#change:not([hidden])")
        assert pg.is_hidden("#app")  # no console before the password changes
        for weak in ("Legion", "short1A!", "alllowercaseletters", "Abcdefghijkl"):
            pg.fill("#np", weak); pg.fill("#np2", weak)
            assert pg.is_disabled("#changeBtn"), weak
        pg.fill("#np", "Nova-Senha-Forte-77"); pg.fill("#np2", "Nova-Senha-Forte-78")
        assert pg.is_disabled("#changeBtn")
        pg.fill("#np2", "Nova-Senha-Forte-77"); pg.click("#changeBtn")
        pg.wait_for_selector("#mfa:not([hidden])")
        assert pg.is_hidden("#app")
        pg.fill("#code", "12ab"); pg.click("#mfaForm button.primary")
        assert pg.is_hidden("#app")
        pg.fill("#code", "123456"); pg.click("#mfaForm button.primary")
        pg.wait_for_selector("#app:not([hidden])")
        pg.click("#links a[data-k=users]")
        pg.wait_for_selector(".chip.sample")
        assert "SAMPLE DATA" in pg.inner_text("#view")
        # the directory starts collapsed: rows exist, but no detail or action is loaded until one is opened
        assert pg.locator("details.acc").count() >= 1
        assert pg.locator("details.acc[open]").count() == 0
        assert pg.locator("button[data-act]").count() == 0
        first_mail = pg.evaluate("D.sample_users[0].email")
        assert first_mail not in pg.inner_text("#view")  # details are not rendered before the row is opened
        pg.click("details.acc >> nth=0 >> summary")
        pg.wait_for_selector("details.acc[open] button[data-act=suspend]")
        pg.click("button[data-act=suspend]")
        pg.fill("#cPhrase", "wrong"); pg.fill("#cCode", "123456"); pg.click("#cOk")
        assert "não confere" in pg.inner_text("#cErr")
        pg.fill("#cPhrase", "suspend u-sample01"); pg.fill("#cCode", "000"); pg.click("#cOk")
        assert "inválido" in pg.inner_text("#cErr")
        pg.fill("#cCode", "123456"); pg.click("#cOk")
        assert pg.inner_text("#view").count("SUSPENSO") == 2
        pg.click("#links a[data-k=health]")
        pg.wait_for_selector(".empty")
        assert "Nenhuma métrica é inventada" in pg.inner_text("#view")
        assert not errors, errors
        m = b.new_page(viewport={"width": 360, "height": 740})
        m.goto(PAGE.as_uri()); m.keyboard.press("Enter"); m.wait_for_selector("#login:not([hidden])")
        assert not m.evaluate("document.documentElement.scrollWidth>innerWidth")
        b.close()
