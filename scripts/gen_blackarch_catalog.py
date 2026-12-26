#!/usr/bin/env python3
"""Builds store/airootfs/usr/share/nightmare/store/blackarch.json from a checkout of github.com/BlackArch/blackarch.

Data comes only from the PKGBUILD files and the maintainers' lists (official, broken, python2-tools);
nothing is invented. Fields that a PKGBUILD does not state stay empty. Usage:
    python3 scripts/gen_blackarch_catalog.py /path/to/blackarch [output.json]
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

SCALAR = re.compile(r"""^(pkgname|pkgver|pkgrel|pkgdesc|url)=(?:'([^']*)'|"([^"]*)"|(\S*))\s*$""", re.M)
ARRAY = re.compile(r"^(groups|arch|license|depends)=\(([^)]*)\)", re.M | re.S)
ITEM = re.compile(r"""'([^']*)'|"([^"]*)"|(\S+)""")

# BlackArch group name -> readable category (the group list is the maintainers' own taxonomy).
CATEGORY = {
    "blackarch-anti-forensic": "Anti-forense", "blackarch-automation": "Automação", "blackarch-backdoor": "Backdoors (pesquisa)",
    "blackarch-binary": "Binários", "blackarch-bluetooth": "Bluetooth", "blackarch-code-audit": "Auditoria de código",
    "blackarch-cracker": "Quebra de senhas", "blackarch-crypto": "Criptografia", "blackarch-database": "Bancos de dados",
    "blackarch-debugger": "Depuradores", "blackarch-decompiler": "Decompiladores", "blackarch-defensive": "Defesa",
    "blackarch-disassembler": "Disassemblers", "blackarch-dos": "Negação de serviço (laboratório)", "blackarch-drone": "Drones",
    "blackarch-exploitation": "Exploração", "blackarch-fingerprint": "Fingerprinting", "blackarch-firmware": "Firmware",
    "blackarch-forensic": "Forense", "blackarch-fuzzer": "Fuzzers", "blackarch-hardware": "Hardware",
    "blackarch-honeypot": "Honeypots", "blackarch-ids": "Detecção de intrusão", "blackarch-keylogger": "Keyloggers (pesquisa)",
    "blackarch-malware": "Malware (análise)", "blackarch-misc": "Diversos", "blackarch-mobile": "Mobile",
    "blackarch-networking": "Redes", "blackarch-nfc": "NFC", "blackarch-packer": "Packers", "blackarch-proxy": "Proxies",
    "blackarch-radio": "Rádio", "blackarch-recon": "Reconhecimento", "blackarch-reversing": "Engenharia reversa",
    "blackarch-scanner": "Scanners", "blackarch-sniffer": "Sniffers", "blackarch-social": "Engenharia social (treinamento)",
    "blackarch-spoof": "Spoofing (laboratório)", "blackarch-stego": "Esteganografia", "blackarch-tunnel": "Túneis",
    "blackarch-unpacker": "Unpackers", "blackarch-voip": "VoIP", "blackarch-webapp": "Aplicações web",
    "blackarch-windows": "Windows", "blackarch-wireless": "Wireless", "blackarch-config": "Configuração",
    "blackarch-ics": "Industrial (ICS/OT)", "blackarch-gnss": "GNSS",
}


def items(text: str) -> list[str]:
    return [a or b or c for a, b, c in ITEM.findall(re.sub(r"#.*", "", text))]


def parse(pkgbuild: str) -> dict:
    out: dict = {}
    for key, a, b, c in SCALAR.findall(pkgbuild):
        out.setdefault(key, a or b or c)
    for key, body in ARRAY.findall(pkgbuild):
        out.setdefault(key, items(body))
    return out


def read_list(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    return {ln.split()[0] for ln in path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip() and not ln.startswith("#")}


def build(root: Path) -> dict:
    broken = read_list(root / "lists" / "broken")
    py2 = read_list(root / "lists" / "python2-tools")
    entries = []
    for pkg in sorted((root / "packages").iterdir()):
        f = pkg / "PKGBUILD"
        if not f.is_file():
            continue
        d = parse(f.read_text(encoding="utf-8", errors="replace"))
        name = d.get("pkgname") or pkg.name
        groups = [g for g in d.get("groups", []) if g != "blackarch"]
        deps = d.get("depends", [])
        uses_py2 = any(x.startswith("python2") for x in deps) or name in py2
        status = "broken" if name in broken else ("python2-eol" if uses_py2 else "ok")
        entries.append({
            "name": name, "version": f"{d.get('pkgver','')}-{d.get('pkgrel','')}".strip("-"), "desc": d.get("pkgdesc", ""),
            "url": d.get("url", ""), "license": d.get("license", []), "arch": d.get("arch", []),
            "groups": groups, "categories": sorted({CATEGORY.get(g, g.replace("blackarch-", "").title()) for g in groups}),
            "depends": deps, "status": status, "origin": "blackarch",
        })
    official = []
    for ln in (root / "lists" / "official").read_text(encoding="utf-8", errors="replace").splitlines():
        parts = ln.split()
        if parts and not ln.startswith("#"):
            official.append({"name": parts[0], "groups": parts[1:], "categories": sorted({CATEGORY.get(g, g.replace("blackarch-", "").title()) for g in parts[1:]}),
                             "origin": "arch-official", "status": "ok", "desc": "", "version": "", "url": "", "license": [], "arch": [], "depends": []})
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
    date = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%cs"], capture_output=True, text=True, check=False).stdout.strip()
    names = {e["name"] for e in entries}
    official = [o for o in official if o["name"] not in names]
    return {"schema": 1, "source": "https://github.com/BlackArch/blackarch", "commit": head, "commit_date": date,
            "note": "Gerado dos PKGBUILD e das listas do mantenedor. Versao e a do repositorio de PKGBUILD, nao necessariamente a compilada no mirror. Disponibilidade real e checada com pacman -Si no sistema.",
            "tools": entries + official}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cat = build(Path(sys.argv[1]))
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "store/airootfs/usr/share/nightmare/store/blackarch.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cat, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(cat['tools'])} tools -> {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
