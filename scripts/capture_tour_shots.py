#!/usr/bin/env python3
"""Screenshots used by the tour. Night answers from the real knowledge base; the Owner Console shows EXAMPLE data."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "desktop/airootfs/usr/share/nightmare/tour"
EV = ROOT / "docs/evidence"
sys.path[:0] = [str(ROOT / "ai-future/src"), str(ROOT / "identity/src")]


def jpg(src: Path, name: str) -> None:
    im = Image.open(src).convert("RGB")
    im.thumbnail((1280, 800))
    im.save(OUT / name, quality=84, optimize=True)


def main() -> int:
    from nightmare_ai import knowledge as kn
    from nightmare_ai import webui
    from nightmare_identity import consolegui

    example = {"viewer": "exemplo", "role": "owner", "mfa_required_for": ["identity.manage"],
               "users": [{"name": "exemplo", "uid": 1000, "role": "owner", "locked": False, "password_changed": True, "mfa": True, "id": "NM-EXMP-0000-0001"},
                         {"name": "analista", "uid": 1001, "role": "analyst", "locked": False, "password_changed": False, "mfa": False, "id": "NM-EXMP-0000-0002"}],
               "audit": {"ok": True, "count": 3, "reason": "", "anchored": True},
               "recent": [{"seq": 3, "ts": "2026-01-01T12:02:00Z", "actor": "exemplo", "action": "console.gui", "target": None, "outcome": "ok"},
                          {"seq": 2, "ts": "2026-01-01T12:01:00Z", "actor": "exemplo", "action": "mfa.enroll", "target": "exemplo", "outcome": "ok"},
                          {"seq": 1, "ts": "2026-01-01T12:00:00Z", "actor": "exemplo", "action": "identity.manage", "target": "analista", "outcome": "ok"}]}
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        base = json.loads((ROOT / "ai-future/airootfs/usr/share/nightmare/knowledge/knowledge.json").read_text(encoding="utf-8"))["chunks"]
        srv, tok = webui.make_server(Path(tmp), token="tok", base=base)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1040, "height": 650}, reduced_motion="reduce")
        page.goto(f"http://127.0.0.1:{srv.server_address[1]}/{tok}/")
        page.fill("#q", "Como funciona o Nightmare ID?")
        page.keyboard.press("Enter")
        page.wait_for_selector(".src")
        page.screenshot(path=str(Path(tmp) / "night.png"))
        jpg(Path(tmp) / "night.png", "night.jpg")
        srv.shutdown()

        page.route("http://owner.local/**", lambda r: r.fulfill(body=json.dumps(example), content_type="application/json") if r.request.url.endswith("overview")
                   else r.fulfill(body=consolegui.PAGE.replace("</body>", "<div style='position:fixed;right:12px;bottom:10px;color:#FF781F;font:12px sans-serif'>DADOS DE EXEMPLO</div></body>"), content_type="text/html; charset=utf-8"))
        page.goto("http://owner.local/tok/")
        page.wait_for_selector("#users tr")
        page.screenshot(path=str(Path(tmp) / "owner.png"))
        jpg(Path(tmp) / "owner.png", "owner.jpg")
        b.close()
    for src, name in (("glass-desktop-mockup.png", "desktop.jpg"), ("glass-startmenu-mockup.png", "menu.jpg"), ("store-tools.png", "store.jpg"),
                      ("store-github.png", "github.jpg"), ("grub-uefi.png", "grub.jpg"), ("boot-anim-2.png", "splash.jpg")):
        jpg(EV / src, name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
