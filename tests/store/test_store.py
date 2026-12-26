import json
from pathlib import Path

import pytest

from nightmare_store import cli
from nightmare_store.catalog import Catalog
from nightmare_store.plan import make_plan, run_plan

REAL = Path("store/airootfs/usr/share/nightmare/store")


@pytest.fixture()
def tiny(tmp_path):
    ba = {"tools": [
        {"name": "nmap", "origin": "arch-official", "status": "ok", "groups": ["blackarch-scanner"], "categories": ["Scanners"], "desc": "Network mapper"},
        {"name": "aircrack-ng", "origin": "arch-official", "status": "ok", "groups": ["blackarch-wireless"], "categories": ["Wireless"]},
        {"name": "oldtool", "origin": "blackarch", "status": "python2-eol", "groups": ["blackarch-scanner"], "categories": ["Scanners"]},
        {"name": "brokentool", "origin": "blackarch", "status": "broken", "groups": [], "categories": ["Diversos"]},
    ]}
    kali = {"tools": [{"name": "nmap"}, {"name": "kaliexclusive"}, {"name": "aircrack-ng"}]}
    (tmp_path / "blackarch.json").write_text(json.dumps(ba))
    (tmp_path / "kali.json").write_text(json.dumps(kali))
    return Catalog.load(tmp_path)


def test_merge_marks_kali_only_and_overlap(tiny):
    assert tiny.by_name["nmap"].in_kali and "kali" in tiny.by_name["nmap"].sources
    e = tiny.by_name["kaliexclusive"]
    assert e.status == "kali-only" and not e.installable


def test_search_is_accent_and_case_insensitive(tiny):
    assert [e.name for e in tiny.search("NMAP")][0] == "nmap"
    assert tiny.search(category="Wireless")[0].name == "aircrack-ng"


def test_plan_excludes_unsafe_and_explains(tiny):
    plan = make_plan(tiny, ["nmap", "oldtool", "brokentool", "kaliexclusive", "nope", "bad name;rm"])
    assert plan.install == ["nmap"]
    reasons = dict(plan.skipped)
    assert "Python 2" in reasons["oldtool"] and "quebrado" in reasons["brokentool"] and "APT" in reasons["kaliexclusive"]
    assert "invalido" in reasons["bad name;rm"]
    assert plan.command()[:4] == ["pacman", "-S", "--needed", "--"]


def test_offensive_tools_get_authorization_notice(tiny):
    assert any("autorizada" in n for n in make_plan(tiny, ["aircrack-ng"]).notices)
    assert not make_plan(tiny, ["nmap"]).notices


def test_nothing_runs_without_confirmation(tiny, tmp_path):
    called = []
    plan = make_plan(tiny, ["nmap"])
    assert run_plan(plan, False, runner=lambda c: called.append(c) or 0, hist=tmp_path / "h") == 2
    assert called == []
    assert run_plan(plan, True, runner=lambda c: called.append(c) or 0, hist=tmp_path / "h") == 0
    assert called[0][-1] == "nmap"
    assert json.loads((tmp_path / "h").read_text().splitlines()[0])["packages"] == ["nmap"]


def test_large_plan_needs_flag(tiny, tmp_path):
    plan = make_plan(tiny, ["nmap"])
    plan.large = True
    assert run_plan(plan, True, runner=lambda c: 0, hist=tmp_path / "h") == 2
    assert run_plan(plan, True, allow_large=True, runner=lambda c: 0, hist=tmp_path / "h") == 0


def test_cli_install_cancelled_without_typed_confirmation(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _="": "nao")
    rc = cli.main(["--catalog", str(REAL), "install", "nmap"])
    assert rc == 0 and "Cancelado" in capsys.readouterr().out


def test_real_catalogs_are_consistent():
    cat = Catalog.load(REAL)
    assert len(cat.entries) > 4000
    for name in ("aircrack-ng", "nmap", "hashcat", "kismet", "wifite", "gobuster", "ghidra"):
        assert cat.by_name[name].installable, name
        assert cat.by_name[name].in_kali, name
    assert cat.by_name["aircrack-ng"].offensive
    assert cat.meta["blackarch"]["commit"] and "github.com/BlackArch" in cat.meta["blackarch"]["source"]
    assert any(e.status == "kali-only" for e in cat.entries)
    assert "blackarch-wireless" in cat.collections()
