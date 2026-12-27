import json
import subprocess
import sys
from pathlib import Path

import pytest

from nightmare_desktop import tour

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = json.loads((ROOT / "desktop/tour/script.json").read_text(encoding="utf-8"))
TOUR_DIR = ROOT / "desktop/airootfs/usr/share/nightmare/tour"


def test_generated_page_is_current():
    assert subprocess.run([sys.executable, str(ROOT / "scripts/gen_tour.py"), "--check"]).returncode == 0


def test_script_is_complete_and_night_introduces_himself():
    slides = SCRIPT["slides"]
    assert len(slides) >= 10 and SCRIPT["narrator"] == "Night"
    assert "Eu sou o Night, o assistente do Nightmare OS" in slides[0]["text"]
    ids = [s["id"] for s in slides]
    assert len(set(ids)) == len(ids)
    for s in slides:
        assert s["title"] and s["bullets"] and len(s["text"].split()) >= 40
        if s.get("image"):
            assert (TOUR_DIR / s["image"]).is_file()


def test_script_makes_no_claims_the_project_cannot_back():
    text = " ".join(s["text"] for s in SCRIPT["slides"]).lower()
    for banned in ("garantido", "100%", "perfeito", "totalmente seguro"):
        assert banned not in text
    assert "experimental" in text and "ainda" in text


def test_first_run_flag_and_launcher(tmp_path):
    assert tour.should_show_first_run(tmp_path)
    tour.mark_done(tmp_path)
    assert not tour.should_show_first_run(tmp_path)
    page = tmp_path / "index.html"
    page.write_text("x")
    calls = []
    assert tour.open_page(page, which=lambda n: "/bin/" + n if n == "xdg-open" else None, run=lambda a, **k: calls.append(a)) is True
    assert calls == [["/bin/xdg-open", page.as_uri()]]
    assert tour.open_page(tmp_path / "none.html") is False


def test_autostart_runs_once_and_launcher_is_executable_in_the_image():
    auto = (ROOT / "desktop/airootfs/etc/xdg/autostart/nightmare-tour.desktop").read_text()
    assert "nightmare-tour --first-run" in auto
    assert "/usr/bin/nightmare-tour 0:0:755" in (ROOT / "desktop/airootfs/permissions.txt").read_text()


def test_page_renders_in_a_browser(tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    errors = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((TOUR_DIR / "index.html").as_uri())
        pw.expect(page.locator("h1")).to_have_text("Olá, eu sou o Night")
        for _ in range(len(SCRIPT["slides"]) - 1):
            page.keyboard.press("ArrowRight")
        pw.expect(page.locator("h1")).to_have_text(SCRIPT["slides"][-1]["title"])
        pw.expect(page.locator("#next")).to_have_text("Concluir")
        page.keyboard.press("Home") if False else None
        b.close()
    assert errors == []
