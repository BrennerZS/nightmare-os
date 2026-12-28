"""Catalogue: BlackArch (from the maintainers' PKGBUILD files) merged with the official Kali tool index.

Nothing is invented here. A Kali tool without a BlackArch or Arch package of the same name is reported as
"kali-only": it exists in Kali (Debian, APT) and Nightmare OS never mixes APT with pacman, so it is not installable.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DIR = Path("/usr/share/nightmare/store")
OFFENSIVE = {"Exploração", "Quebra de senhas", "Wireless", "Spoofing (laboratório)", "Negação de serviço (laboratório)",
             "Engenharia social (treinamento)", "Backdoors (pesquisa)", "Keyloggers (pesquisa)", "Bluetooth", "NFC", "Drones", "Rádio"}


@dataclass
class Entry:
    name: str
    sources: list[str]  # "blackarch", "arch-official", "kali"
    status: str  # ok | python2-eol | broken | kali-only
    installable: bool
    desc: str = ""
    version: str = ""
    url: str = ""
    license: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    depends: list[str] = field(default_factory=list)
    in_kali: bool = False

    @property
    def offensive(self) -> bool:
        return any(c in OFFENSIVE for c in self.categories)

    def to_dict(self) -> dict:
        d = dict(self.__dict__)
        d["offensive"] = self.offensive
        return d


NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._@:-]*$")


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


class Catalog:
    def __init__(self, entries: list[Entry], meta: dict):
        self.entries = entries
        self.meta = meta
        self.by_name = {e.name: e for e in entries}

    @classmethod
    def load(cls, directory: Path | str = DEFAULT_DIR) -> "Catalog":
        d = Path(directory)
        ba = json.loads((d / "blackarch.json").read_text(encoding="utf-8"))
        entries: dict[str, Entry] = {}
        for t in ba["tools"]:
            if not NAME_OK.match(t["name"]):
                continue  # leftovers of the upstream parser such as "$_pkgname" or "("
            origin = t.get("origin", "blackarch")
            entries[t["name"]] = Entry(
                name=t["name"], sources=[origin], status=t.get("status", "ok"), installable=t.get("status", "ok") == "ok",
                desc=t.get("desc", ""), version=t.get("version", ""), url=t.get("url", ""), license=t.get("license", []),
                categories=t.get("categories", []), groups=t.get("groups", []), depends=t.get("depends", []),
            )
        kali_meta: dict = {}
        kfile = d / "kali.json"
        if kfile.is_file():
            kali = json.loads(kfile.read_text(encoding="utf-8"))
            kali_meta = {k: kali.get(k) for k in ("source", "retrieved", "note")}
            for t in kali["tools"]:
                if t["name"] in entries:
                    entries[t["name"]].in_kali = True
                    entries[t["name"]].sources.append("kali")
                else:
                    entries[t["name"]] = Entry(name=t["name"], sources=["kali"], status="kali-only", installable=False,
                                               categories=["Somente no Kali"], in_kali=True)
        meta = {"blackarch": {k: ba.get(k) for k in ("source", "commit", "commit_date", "note")}, "kali": kali_meta}
        return cls(sorted(entries.values(), key=lambda e: e.name), meta)

    def search(self, query: str = "", category: str = "", status: str = "", source: str = "", limit: int = 50) -> list[Entry]:
        q = _fold(query.strip())
        out = []
        for e in self.entries:
            if category and category not in e.categories:
                continue
            if status and e.status != status:
                continue
            if source and source not in e.sources:
                continue
            if q and q not in _fold(e.name) and q not in _fold(e.desc):
                continue
            out.append(e)
        # exact and prefix matches first
        out.sort(key=lambda e: (_fold(e.name) != q, not _fold(e.name).startswith(q), e.name))
        return out[:limit] if limit else out

    def categories(self) -> dict[str, int]:
        count: dict[str, int] = {}
        for e in self.entries:
            for c in e.categories:
                count[c] = count.get(c, 0) + 1
        return dict(sorted(count.items(), key=lambda kv: (-kv[1], kv[0])))

    def collections(self) -> dict[str, list[str]]:
        """BlackArch group name -> installable package names (the maintainers' own grouping)."""
        out: dict[str, list[str]] = {}
        for e in self.entries:
            if not e.installable:
                continue
            for g in e.groups:
                out.setdefault(g, []).append(e.name)
        return dict(sorted(out.items()))

    def similar(self, name: str, limit: int = 5) -> list[str]:
        q = _fold(name)
        return [e.name for e in self.entries if e.installable and (q in _fold(e.name) or _fold(e.name) in q)][:limit]
