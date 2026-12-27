#!/usr/bin/env python3
"""Builds the knowledge base of Night from the project's docs. `--check` fails when the committed file is stale."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ai-future/airootfs/usr/share/nightmare/knowledge/knowledge.json"
SKIP = ("docs/evidence/",)
MAX = 900


def sources() -> list[Path]:
    files = sorted((ROOT / "docs").glob("*.md")) + sorted((ROOT / "docs/adr").glob("*.md"))
    # hidden folders (.pytest_cache) exist only on some machines
    files += sorted(p for p in ROOT.glob("*/README.md") if not p.parent.name.startswith("."))
    return [f for f in files if not any(s in f.as_posix() for s in SKIP)]


def scrub(text: str) -> str:
    return re.sub(r"\bLegion\b", "<senha-de-teste>", text)  # the public dev password must not ship in production images


def chunks_of(path: Path) -> list[dict]:
    rel = path.relative_to(ROOT).as_posix()
    out, title, buf = [], path.stem, []

    def flush() -> None:
        body = scrub(" ".join(buf)).strip()
        for i in range(0, len(body), MAX):
            part = body[i:i + MAX].strip()
            if len(part) > 40:
                out.append({"source": rel, "title": title, "text": part})
        buf.clear()

    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^#{1,4}\s+(.*)", line)
        if m:
            flush()
            title = scrub(m.group(1).strip())
        elif line.strip() and not line.lstrip().startswith("|"):
            buf.append(re.sub(r"[`*_]", "", line.strip()))
    flush()
    return out


def build() -> str:
    chunks = [c for f in sources() for c in chunks_of(f)]
    return json.dumps({"version": 1, "count": len(chunks), "chunks": chunks}, ensure_ascii=False, indent=0) + "\n"


def main(argv: list[str]) -> int:
    data = build()
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != data:
            print("knowledge base is stale: run python3 scripts/gen_knowledge.py", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(data, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(data)//1024} KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
