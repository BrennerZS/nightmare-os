#!/usr/bin/env python3
"""Renders the tour page into a narrated MP4.

Usage: render_tour_video.py OUT.mp4 [--voice-dir DIR]
DIR may hold `<slide id>.mp3` recordings (for example from ElevenLabs). Slides without one are read by RHVoice
(packages rhvoice and rhvoice-brazilian-portuguese), an offline pt-BR voice that sounds synthetic.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "desktop/airootfs/usr/share/nightmare/tour/index.html"
SCRIPT = ROOT / "desktop/tour/script.json"
VOICE = "Leticia-F123"
SAY = [(r"\bNightmare\b", "Náitmér"), (r"\bNight\b", "Náit"), (r"\bKali\b", "Cáli"), (r"\bGitHub\b", "Guit rãb"),
       (r"\bOwner Console\b", "Ôuner Console"), (r"\bOS\b", "ó ésse"), (r"\bArch\b", "Arch"), (r"N M,", "ene eme,")]


def run(*cmd: str) -> None:
    subprocess.run(cmd, check=True)


def seconds(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True)
    return float(out.stdout)


def narrate(slide: dict, voice_dir: Path | None, tmp: Path) -> tuple[Path, str]:
    given = voice_dir / f"{slide['id']}.mp3" if voice_dir else None
    if given and given.is_file():
        return given, "gravação"
    text = slide["text"]
    for pattern, spoken in SAY:
        text = re.sub(pattern, spoken, text)
    wav = tmp / f"{slide['id']}.wav"
    subprocess.run(["RHVoice-test", "-p", VOICE, "-r", "96", "-o", str(wav)], input=text, text=True, check=True)
    return wav, "rhvoice"


def main(argv: list[str]) -> int:
    out = Path(argv[0])
    voice_dir = Path(argv[argv.index("--voice-dir") + 1]) if "--voice-dir" in argv else None
    slides = json.loads(SCRIPT.read_text(encoding="utf-8"))["slides"]
    with tempfile.TemporaryDirectory() as tmp_name, sync_playwright() as p:
        tmp = Path(tmp_name)
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(PAGE.as_uri())
        page.add_style_tag(content="footer{display:none}main{min-height:0;max-width:1860px;grid-template-columns:minmax(300px,4fr) minmax(300px,8fr)}.cap{max-width:1800px;font-size:21px}li{font-size:21px}header{padding:14px 32px}")
        parts, used = [], {}
        for n, s in enumerate(slides):
            page.wait_for_timeout(600)
            png = tmp / f"s{n:02d}.png"
            page.screenshot(path=str(png))
            page.keyboard.press("ArrowRight")
            audio, kind = narrate(s, voice_dir, tmp)
            used[kind] = used.get(kind, 0) + 1
            dur = seconds(audio) + 1.2
            clip = tmp / f"s{n:02d}.mp4"
            run("ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", str(png), "-i", str(audio),
                "-filter_complex", f"[0:v]fade=t=in:st=0:d=0.4,fade=t=out:st={dur - 0.4:.2f}:d=0.4,format=yuv420p[v];"
                f"[1:a]adelay=450|450,aresample=48000,aformat=channel_layouts=stereo,afade=t=in:st=0.45:d=0.03,apad[a]",
                "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "pcm_s16le",
                "-f", "matroska", str(clip))
            parts.append(clip)
        b.close()
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{c}'\n" for c in parts))
        run("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "copy",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out))
    print(out, used)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
