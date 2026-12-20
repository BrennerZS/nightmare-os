"""Package size report built from the pacman local database inside an image root.

The ISO is produced by mkarchiso; the installed-package list and exact installed sizes
live in <airootfs>/var/lib/pacman/local/<name>-<version>/desc. Parsing those files gives
exact byte counts without needing pacman or network access, so the same code runs in CI,
on a build host and in unit tests.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

REVIEW_LICENSE_HINTS = ("custom", "licenseref", "unknown", "proprietary", "nonfree", "non-free", "unfree")
STALE_DAYS = 548  # ~18 months
RECENT_DAYS = 183  # ~6 months


@dataclass
class Package:
    name: str
    version: str
    size: int
    licenses: list[str] = field(default_factory=list)
    url: str = ""
    builddate: int | None = None
    packager: str = ""
    reason: int | None = None  # 0 = explicitly installed, 1 = dependency
    depends: list[str] = field(default_factory=list)
    repo: str | None = None
    tier: str | None = None


def parse_desc(text: str) -> dict[str, list[str]]:
    """Parse a pacman 'desc' file: '%KEY%' header, value lines, blank line."""
    out: dict[str, list[str]] = {}
    key: str | None = None
    for line in text.splitlines():
        if re.fullmatch(r"%[A-Z0-9]+%", line):
            key = line.strip("%")
            out[key] = []
        elif not line.strip():
            key = None
        elif key is not None:
            out[key].append(line.strip())
    return out


def _first(desc: dict[str, list[str]], key: str, default: str = "") -> str:
    values = desc.get(key) or []
    return values[0] if values else default


def _int(value: str) -> int | None:
    try:
        return int(value)
    except ValueError:
        return None


def load_local_db(root: str | Path) -> list[Package]:
    """Read every installed package below <root>/var/lib/pacman/local."""
    db = Path(root) / "var" / "lib" / "pacman" / "local"
    if not db.is_dir():
        raise FileNotFoundError(f"pacman local database not found: {db}")
    packages: list[Package] = []
    for desc_file in sorted(db.glob("*/desc")):
        desc = parse_desc(desc_file.read_text(encoding="utf-8", errors="replace"))
        name = _first(desc, "NAME")
        if not name:
            continue
        packages.append(
            Package(
                name=name,
                version=_first(desc, "VERSION"),
                size=_int(_first(desc, "SIZE", "0")) or 0,
                licenses=desc.get("LICENSE", []),
                url=_first(desc, "URL"),
                builddate=_int(_first(desc, "BUILDDATE")),
                packager=_first(desc, "PACKAGER"),
                reason=_int(_first(desc, "REASON", "0")),
                depends=desc.get("DEPENDS", []),
            )
        )
    return packages


def maintenance_state(builddate: int | None, now: float | None = None) -> str:
    """Indicator only: age of the packaged build, not a statement about upstream health."""
    if not builddate:
        return "unknown"
    days = ((time.time() if now is None else now) - builddate) / 86400
    if days <= RECENT_DAYS:
        return "recent"
    if days <= STALE_DAYS:
        return "ok"
    return "stale"


def needs_license_review(licenses: list[str]) -> bool:
    joined = " ".join(licenses).lower()
    return any(hint in joined for hint in REVIEW_LICENSE_HINTS)


def build_report(
    packages: list[Package],
    *,
    iso_size: int | None,
    limit: int,
    version: str,
    tier_of: dict[str, str] | None = None,
    repo_of: dict[str, str] | None = None,
    manifest: list[dict] | None = None,
    forbidden: list[re.Pattern[str]] | None = None,
    now: float | None = None,
    top: int = 25,
) -> dict:
    tier_of = tier_of or {}
    repo_of = repo_of or {}
    for pkg in packages:
        pkg.tier = tier_of.get(pkg.name, "dependency" if pkg.reason == 1 else "unclassified")
        pkg.repo = repo_of.get(pkg.name)
    total_installed = sum(p.size for p in packages)
    tiers: dict[str, dict[str, int]] = {}
    for pkg in packages:
        entry = tiers.setdefault(pkg.tier or "unclassified", {"packages": 0, "installed_bytes": 0})
        entry["packages"] += 1
        entry["installed_bytes"] += pkg.size
    ranked = sorted(packages, key=lambda p: p.size, reverse=True)
    by_name = {p.name: p for p in packages}
    tools = []
    for item in manifest or []:
        pkg = by_name.get(item["package"])
        tools.append(
            {
                **item,
                "installed": pkg is not None,
                "version": pkg.version if pkg else None,
                "installed_bytes": pkg.size if pkg else None,
                "licenses": pkg.licenses if pkg else [],
                "maintenance": maintenance_state(pkg.builddate, now) if pkg else "not-installed",
            }
        )
    ai_hits = sorted(p.name for p in packages for pat in (forbidden or []) if pat.search(p.name))
    return {
        "version": version,
        "iso_bytes": iso_size,
        "limit_bytes": limit,
        "margin_bytes": None if iso_size is None else limit - iso_size,
        "package_count": len(packages),
        "installed_bytes_total": total_installed,
        "by_tier": dict(sorted(tiers.items(), key=lambda kv: kv[1]["installed_bytes"], reverse=True)),
        "largest": [asdict(p) for p in ranked[:top]],
        "license_review": sorted(p.name for p in packages if needs_license_review(p.licenses)),
        "stale": sorted(p.name for p in packages if maintenance_state(p.builddate, now) == "stale"),
        "forbidden_ai_packages": ai_hits,
        "tools": tools,
        "packages": [asdict(p) for p in sorted(packages, key=lambda p: p.name)],
    }


def _mib(value: int | None) -> str:
    return "-" if value is None else f"{value / 1048576:,.1f} MiB"


def render_markdown(rep: dict) -> str:
    out: list[str] = [f"# Relatório de pacotes — Nightmare OS {rep['version']}", ""]
    if rep["iso_bytes"] is None:
        out.append(f"- ISO: não informada (limite: {rep['limit_bytes']:,} bytes)")
    else:
        verdict = "DENTRO do limite" if rep["margin_bytes"] >= 0 else "ACIMA do limite (build deve falhar)"
        out.append(
            f"- ISO: {rep['iso_bytes']:,} bytes de {rep['limit_bytes']:,} — margem {rep['margin_bytes']:,} bytes — **{verdict}**"
        )
    out.append(f"- Pacotes instalados: {rep['package_count']} — tamanho instalado total: {_mib(rep['installed_bytes_total'])}")
    out.append("- Nada é removido automaticamente: ao estourar o limite o build falha e este relatório mostra os maiores itens.")
    out += ["", "## Resumo por camada", "", "| Camada | Pacotes | Tamanho instalado |", "|---|---:|---:|"]
    for tier, data in rep["by_tier"].items():
        out.append(f"| {tier} | {data['packages']} | {_mib(data['installed_bytes'])} |")
    out += ["", "## Maiores pacotes", "", "| # | Pacote | Versão | Repositório | Camada | Instalado | Licença |", "|---:|---|---|---|---|---:|---|"]
    for i, p in enumerate(rep["largest"], 1):
        out.append(
            f"| {i} | {p['name']} | {p['version']} | {p['repo'] or '?'} | {p['tier']} | {_mib(p['size'])} | {', '.join(p['licenses']) or '-'} |"
        )
    out += ["", "## Licenças para revisão antes de redistribuir", ""]
    out += [f"- {n}" for n in rep["license_review"]] or ["- nenhuma sinalizada"]
    out += ["", "## Pacotes com build antigo (> ~18 meses; indicador, não prova de abandono)", ""]
    out += [f"- {n}" for n in rep["stale"]] or ["- nenhum"]
    out += ["", "## Verificação: sem runtimes/modelos de IA na v1", ""]
    out += [f"- ERRO: {n}" for n in rep["forbidden_ai_packages"]] or ["- ok: nenhum pacote de IA instalado"]
    if rep["tools"]:
        out += [
            "",
            "## Ferramentas do manifesto",
            "",
            "| Ferramenta | Origem | Versão instalada | Instalado | Licença | Manutenção | Docs |",
            "|---|---|---|---:|---|---|---|",
        ]
        for t in rep["tools"]:
            out.append(
                f"| {t['package']} | {t['origin']} | {t['version'] or '-'} | {_mib(t['installed_bytes'])} | "
                f"{', '.join(t['licenses']) or '-'} | {t['maintenance']} | {t['docs']} |"
            )
    out.append("")
    return "\n".join(out)


def write_report(rep: dict, out_dir: str | Path, stem: str = "packages") -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    js, md = out / f"{stem}.json", out / f"{stem}.md"
    js.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md.write_text(render_markdown(rep), encoding="utf-8")
    return js, md
