#!/usr/bin/env python3
"""Renders the tour page into a silent MP4 (captions on screen). Usage: render_tour_video.py OUT.mp4 [--words-per-second 2.4]"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "desktop/airootfs/usr/share/nightmare/tour/index.html"
SCRIPT = ROOT / "desktop/tour/script.json"


def main(argv: list[str]) -> int:
    out = Path(argv[0])
    wps = float(argv[argv.index("--words-per-second") + 1]) if "--words-per-second" in argv else 2.4
    slides = json.loads(SCRIPT.read_text(encoding="utf-8"))["slides"]
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(PAGE.as_uri())
        parts = []
        for n, s in enumerate(slides):
            page.wait_for_timeout(500)
            page.evaluate("document.querySelector('footer').style.display='none'")
            png = Path(tmp) / f"s{n:02d}.png"
            page.screenshot(path=str(png))
            page.evaluate("document.querySelector('footer').style.display=''")
            page.keyboard.press("ArrowRight")
            dur = max(6.0, len(s["text"].split()) / wps + 1.5)
            clip = Path(tmp) / f"s{n:02d}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(png), "-t", f"{dur:.2f}", "-vf",
                            f"fade=t=in:st=0:d=0.5,fade=t=out:st={dur - 0.5:.2f}:d=0.5,format=yuv420p", "-r", "30", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "20", str(clip)], check=True)
            parts.append(clip)
        b.close()
        lst = Path(tmp) / "list.txt"
        lst.write_text("".join(f"file '{c}'\n" for c in parts))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)], check=True)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
