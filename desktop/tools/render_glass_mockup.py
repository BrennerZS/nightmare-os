#!/usr/bin/env python3
"""Render the HTML/CSS MOCKUPS of the Nightmare Glass desktop to docs/evidence (1920x1080 PNG).

These are mockups drawn in a browser, NOT screenshots of a running Plasma session.
Run from the repository root: python3 desktop/tools/render_glass_mockup.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "branding/src"))
import plasma  # noqa: E402

# (glyph, label, is Nightmare-group app) in the order of main.qml's pinnedIds
PINNED = [
    ("store", "Loja", 1), ("term", "Konsole", 0), ("folder", "Dolphin", 0), ("web", "Falkon", 0),
    ("owner", "Owner Console", 1), ("ai", "Nightmare AI", 1), ("ops", "Nightmare Ops", 1), ("set", "Configurações", 1),
    ("gear", "Ajustes", 0), ("shot", "Spectacle", 0), ("mon", "Monitor", 0), ("ark", "Ark", 0),
]
REC = [
    ("safe", "Restaurar painel padrão", "Volta ao painel original do Plasma"),
    ("term", "Security Arsenal", "A mesma loja, em linha de comando"),
    ("ops", "Nightmare Ops", "Módulos: ferramentas sob demanda, SOC, labs"),
    ("ai", "Nightmare AI", "Execução controlada com auditoria"),
    ("set", "Nightmare Settings", "Estado real do sistema e contas"),
    ("owner", "Owner Console", "Contas, papéis, MFA e auditoria"),
]


def glyph(name: str) -> str:
    return f'<svg><use href="#g-{name}"/></svg>'


def build(menu: bool, wallpaper: Path) -> str:
    html = (ROOT / "desktop/tools/glass_mockup.html").read_text(encoding="utf-8")
    pinned = "".join(
        f'<div class="app{" sel" if i == 0 else ""}"><div class="tile{" nm" if nm else ""}">{glyph(g)}</div><span>{label}</span></div>'
        for i, (g, label, nm) in enumerate(PINNED)
    )
    rec = "".join(f'<div class="row"><div class="tile">{glyph(g)}</div><div><b>{n}</b><span>{c}</span></div></div>' for g, n, c in REC)
    what = "menu iniciar aberto" if menu else "barra de tarefas flutuante"
    html = (html.replace("__WALLPAPER__", wallpaper.as_uri()).replace("__PINNED__", pinned).replace("__REC__", rec)
            .replace("__WHAT__", what).replace("__STARTON__", "on" if menu else ""))
    return html.replace("<body>", '<body class="menu-open">' if menu else "<body>", 1)


def main() -> None:
    out = ROOT / "docs/evidence"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        wall = Path(tmp) / "wallpaper.png"
        wall.write_bytes(plasma.wallpaper())
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        for menu, name in ((False, "glass-desktop-mockup.png"), (True, "glass-startmenu-mockup.png")):
            f = Path(tmp) / "m.html"
            f.write_text(build(menu, wall), encoding="utf-8")
            page.goto(f.as_uri())
            page.wait_for_timeout(300)
            page.screenshot(path=str(out / name))
            print("wrote", (out / name).relative_to(ROOT))
        browser.close()


if __name__ == "__main__":
    main()
