from __future__ import annotations

import json

import pytest

from nightmare_build import evidence


def pkgbuild(clone, name, body):
    d = clone / "packages" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "PKGBUILD").write_text(body, encoding="utf-8")


@pytest.fixture
def clone(tmp_path):
    pkgbuild(tmp_path, "ffuf", "pkgname=ffuf\npkgver=v2.3.0.r7\nurl='https://github.com/ffuf/ffuf'\nlicense=('MIT')\ngroups=('blackarch' 'blackarch-webapp')\n")
    pkgbuild(tmp_path, "autopsy", 'pkgver=4.23.1\nurl="https://example.org/a"\nlicense=(\'MIT\' "Apache-2.0")\n')
    pkgbuild(tmp_path, "blackarch-officials", "pkgname=blackarch-officials\nif [[ $CARCH == x86_64 ]]; then\n  depends=(\n    'nmap'\n    'sqlmap'\n  )\nfi\n")
    return tmp_path


def test_read_pkgbuild_fields(clone):
    info = evidence.read_pkgbuild(clone, "ffuf")
    assert info.pkgver == "v2.3.0.r7" and info.licenses == ("MIT",) and info.url == "https://github.com/ffuf/ffuf"
    assert info.groups == ("blackarch", "blackarch-webapp")
    assert evidence.read_pkgbuild(clone, "autopsy").licenses == ("MIT", "Apache-2.0")
    assert evidence.read_pkgbuild(clone, "missing") is None


def test_officials_depends(clone):
    assert evidence.officials_depends(clone) == {"nmap", "sqlmap"}


def test_officials_missing_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        evidence.officials_depends(tmp_path)


def test_check_manifest_flags_contradictions_and_hints(clone):
    tools = [
        {"package": "ffuf", "origin": "blackarch", "membership": "primary-source"},
        {"package": "nmap", "origin": "arch", "membership": "indirect"},
        {"package": "gone", "origin": "blackarch", "membership": "primary-source"},
        {"package": "sqlmap", "origin": "arch", "membership": "unverified"},
        {"package": "removed", "origin": "arch", "membership": "indirect"},
    ]
    errors, hints = evidence.check_manifest(tools, clone)
    assert any("gone: manifest says primary-source" in e for e in errors)
    assert any("gone: origin is blackarch" in e for e in errors)
    assert any("removed: manifest says indirect" in e for e in errors)
    assert not any("ffuf" in e or "nmap" in e for e in errors)
    assert hints == ["sqlmap: evidence now exists in the clone; membership can be upgraded"]


def test_real_manifest_matches_the_reference_clone_when_present(repo):
    from pathlib import Path

    clone = Path("/home/claude/refs/blackarch")
    if not (clone / "packages").is_dir():
        pytest.skip("BlackArch PKGBUILD clone not available")
    tools = json.loads((repo / "packages" / "manifest.json").read_text(encoding="utf-8"))["tools"]
    errors, _ = evidence.check_manifest(tools, clone)
    assert errors == []
