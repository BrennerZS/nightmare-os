import json
import threading

import pytest

pw = pytest.importorskip("playwright.sync_api")

from nightmare_store.catalog import Catalog  # noqa: E402
from nightmare_store.webui import make_server  # noqa: E402

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
REAL = ROOT / "store/airootfs/usr/share/nightmare/store"


def test_store_page_search_plan_and_github(tmp_path):
    calls = []
    cat = Catalog.load(REAL)
    srv, tok = make_server(cat, launcher=lambda a: calls.append(a) or True, installed=set(),
                           gh_fetch=lambda u: json.dumps({"items": [{"full_name": "o/r", "description": "d", "stargazers_count": 9, "license": {"spdx_id": "MIT"}, "pushed_at": "2026-01-01T00:00:00Z"}]}).encode())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/{tok}/"
    errors = []
    try:
        with pw.sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": 1280, "height": 800})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.goto(url)
            page.wait_for_selector(".card")
            page.fill("input[type=search]", "aircrack")
            pw.expect(page.locator(".card h3").first).to_contain_text("aircrack")
            page.click("button[aria-label='Adicionar ao plano aircrack-ng']")
            assert page.inner_text("#plancount") == "1"
            page.click("#planbtn")
            page.wait_for_selector("text=Instalar no terminal")
            page.click("text=Instalar no terminal")
            page.wait_for_selector("text=Terminal aberto")
            assert calls == [["nightmare-store", "install", "aircrack-ng"]]
            page.screenshot(path=str(ROOT / "docs/evidence/store-tools.png"))
            page.click("nav >> text=GitHub")
            page.fill("input[type=search]", "wifi")
            page.keyboard.press("Enter")
            page.wait_for_selector("text=o/r")
            page.screenshot(path=str(ROOT / "docs/evidence/store-github.png"))
            b.close()
    finally:
        srv.shutdown()
    assert errors == []
