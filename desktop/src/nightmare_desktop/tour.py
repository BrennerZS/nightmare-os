"""Nightmare Tour: first-login walkthrough narrated by "Night", the tour guide of Nightmare OS.

The tour is a static page (/usr/share/nightmare/tour/index.html, generated from desktop/tour/script.json). It opens
once per user (flag file) and any time from the menu. Voice: the narration is written for ElevenLabs, but no audio
files ship in the image (PLANNED); the page offers captions and, if the browser has a Portuguese voice, read-aloud.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PAGE = Path("/usr/share/nightmare/tour/index.html")


def flag_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".config" / "nightmare" / "tour-done"


def should_show_first_run(home: Path | None = None) -> bool:
    return not flag_file(home).exists()


def mark_done(home: Path | None = None) -> None:
    f = flag_file(home)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("1\n", encoding="utf-8")


def open_page(page: Path = PAGE, which=shutil.which, run=subprocess.Popen) -> bool:
    if not page.is_file():
        return False
    url = page.as_uri()
    for browser in ("firefox", "falkon", "xdg-open"):
        exe = which(browser)
        if exe:
            run([exe, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)  # noqa: S603
            return True
    return False


def main(argv: list[str]) -> int:
    first = "--first-run" in argv
    if first and not should_show_first_run():
        return 0
    if os.environ.get("XDG_SESSION_TYPE", "") == "" and first:
        return 0
    ok = open_page()
    if not ok:
        print("nightmare-tour: nao encontrei navegador ou a pagina do tour", file=sys.stderr)
        return 1
    if first:
        mark_done()
    return 0
