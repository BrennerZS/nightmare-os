from __future__ import annotations

import json
import re

import pytest

from nightmare_build import report

NOW = 1_800_000_000  # fixed clock for maintenance classification


def add_pkg(root, name, version, size, licenses=("GPL-3.0-or-later",), builddate=NOW - 86400, reason=0, depends=()):
    d = root / "var" / "lib" / "pacman" / "local" / f"{name}-{version}"
    d.mkdir(parents=True)
    lines = [f"%NAME%\n{name}\n", f"%VERSION%\n{version}\n", f"%SIZE%\n{size}\n", f"%BUILDDATE%\n{builddate}\n", f"%REASON%\n{reason}\n", "%PACKAGER%\nSomeone <x@example.org>\n"]
    if licenses:
        lines.append("%LICENSE%\n" + "\n".join(licenses) + "\n")
    if depends:
        lines.append("%DEPENDS%\n" + "\n".join(depends) + "\n")
    (d / "desc").write_text("\n".join(lines), encoding="utf-8")


@pytest.fixture
def fake_root(tmp_path):
    add_pkg(tmp_path, "base", "3-2", 1_000)
    add_pkg(tmp_path, "nmap", "7.993-2", 26_500_000, licenses=("LicenseRef-Nmap-Public-Source-License-Version-0.95",))
    add_pkg(tmp_path, "glibc", "2.43-1", 40_000_000, reason=1)
    add_pkg(tmp_path, "oldtool", "1-1", 5_000_000, builddate=NOW - 86400 * 900)
    add_pkg(tmp_path, "burpsuite", "2026.12.2-1", 600_000_000, licenses=("custom",))
    add_pkg(tmp_path, "nolicense", "1-1", 10, licenses=())
    return tmp_path


def test_parse_desc_handles_multiline_values():
    d = report.parse_desc("%NAME%\nfoo\n\n%LICENSE%\nMIT\nBSD\n\n%SIZE%\n12\n")
    assert d["NAME"] == ["foo"] and d["LICENSE"] == ["MIT", "BSD"] and d["SIZE"] == ["12"]


def test_load_local_db_exact_sizes(fake_root):
    pkgs = {p.name: p for p in report.load_local_db(fake_root)}
    assert pkgs["nmap"].size == 26_500_000
    assert pkgs["glibc"].reason == 1
    assert len(pkgs) == 6


def test_missing_db_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        report.load_local_db(tmp_path)


def test_maintenance_buckets():
    assert report.maintenance_state(NOW - 86400 * 10, NOW) == "recent"
    assert report.maintenance_state(NOW - 86400 * 300, NOW) == "ok"
    assert report.maintenance_state(NOW - 86400 * 900, NOW) == "stale"
    assert report.maintenance_state(None, NOW) == "unknown"


@pytest.mark.parametrize(
    ("licenses", "flag"),
    [(["MIT"], False), (["GPL-3.0-or-later", "LGPL-2.1"], False), (["custom"], True), (["custom:unknown"], True), (["LicenseRef-Nmap-Public-Source-License-Version-0.95"], True), (["Proprietary"], True), ([], False)],
)
def test_license_review_flag(licenses, flag):
    assert report.needs_license_review(licenses) is flag


def test_report_totals_tiers_and_flags(fake_root):
    pkgs = report.load_local_db(fake_root)
    rep = report.build_report(
        pkgs,
        iso_size=4_000_000_000,
        limit=5_000_000_000,
        version="0.1.0-dev",
        tier_of={"base": "base", "nmap": "security-core", "burpsuite": "security-heavy", "oldtool": "security-core", "nolicense": "base"},
        repo_of={"nmap": "extra"},
        manifest=[{"package": "nmap", "docs": "https://x", "origin": "arch"}, {"package": "ghidra", "docs": "https://y", "origin": "arch"}],
        forbidden=[re.compile("^ollama")],
        now=NOW,
    )
    assert rep["package_count"] == 6
    assert rep["installed_bytes_total"] == 1_000 + 26_500_000 + 40_000_000 + 5_000_000 + 600_000_000 + 10
    assert rep["margin_bytes"] == 1_000_000_000
    assert rep["by_tier"]["dependency"]["packages"] == 1
    assert rep["largest"][0]["name"] == "burpsuite"
    assert rep["license_review"] == ["burpsuite", "nmap"]
    assert rep["stale"] == ["oldtool"]
    tools = {t["package"]: t for t in rep["tools"]}
    assert tools["nmap"]["installed"] and tools["nmap"]["version"] == "7.993-2"
    assert not tools["ghidra"]["installed"] and tools["ghidra"]["maintenance"] == "not-installed"
    assert rep["forbidden_ai_packages"] == []


def test_report_detects_ai_runtime(fake_root):
    add_pkg(fake_root, "ollama", "1-1", 99)
    rep = report.build_report(report.load_local_db(fake_root), iso_size=None, limit=5, version="x", forbidden=[re.compile("^ollama")], now=NOW)
    assert rep["forbidden_ai_packages"] == ["ollama"]


def test_markdown_is_portuguese_and_states_verdict(fake_root):
    pkgs = report.load_local_db(fake_root)
    over = report.build_report(pkgs, iso_size=5_000_000_001, limit=5_000_000_000, version="v", now=NOW)
    assert "ACIMA do limite" in report.render_markdown(over)
    under = report.build_report(pkgs, iso_size=1, limit=5_000_000_000, version="v", now=NOW)
    md = report.render_markdown(under)
    assert "DENTRO do limite" in md and "Nada é removido automaticamente" in md
    none = report.build_report(pkgs, iso_size=None, limit=5_000_000_000, version="v", now=NOW)
    assert "não informada" in report.render_markdown(none)


def test_write_report_files(fake_root, tmp_path):
    rep = report.build_report(report.load_local_db(fake_root), iso_size=10, limit=20, version="v", now=NOW)
    js, md = report.write_report(rep, tmp_path / "out")
    assert json.loads(js.read_text(encoding="utf-8"))["package_count"] == 6
    assert md.read_text(encoding="utf-8").startswith("# Relatório de pacotes")


def test_cli_report_end_to_end(fake_root, tmp_path, nm):
    out = tmp_path / "rep"
    iso = tmp_path / "x.iso"
    iso.write_bytes(b"x" * 100)
    proc = nm("report", "--root", str(fake_root), "--iso", str(iso), "--out-dir", str(out), "--tiers", "security-core")
    assert proc.returncode == 0, proc.stderr
    data = json.loads((out / "packages.json").read_text(encoding="utf-8"))
    assert data["iso_bytes"] == 100 and data["package_count"] == 6
    add_pkg(fake_root, "ollama", "1-1", 1)
    bad = nm("report", "--root", str(fake_root), "--out-dir", str(out))
    assert bad.returncode == 1 and "ollama" in bad.stderr
