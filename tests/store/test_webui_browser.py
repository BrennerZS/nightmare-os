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
    srv, tok = make_server(cat, launcher=lambda a: calls.append(a) or True, installed=set(), run_cmd=lambda argv, emit, env=None: (emit("$ " + " ".join(argv)), 0)[1],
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
            page.wait_for_selector("aside >> button:text-is('Instalar')")
            page.click("button:has-text('No terminal')")
            page.wait_for_selector("text=Terminal aberto")
            assert calls == [["nightmare-store", "install", "aircrack-ng"]]
            page.click("aside >> button:text-is('Instalar')")
            pw.expect(page.locator("[role=dialog] h2")).to_contain_text("Confirmar instalacao")
            page.click("button:has-text('Instalar agora')")
            pw.expect(page.locator("#joblog")).to_contain_text("pkexec")
            pw.expect(page.locator("#jobst")).to_contain_text("Concluido")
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
