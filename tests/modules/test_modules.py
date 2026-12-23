"""Offline tests for the operational modules. All input is synthetic and built inside the test."""

from __future__ import annotations

import ast
import json
import shutil
import struct
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from nightmare_modules import forensics, gaming, gnss, government, industrial, intelligence, labs, ops, soc, store, tools
from nightmare_modules.common import Result

SRC = Path(__file__).resolve().parents[2] / "modules" / "src" / "nightmare_modules"


# ---- tools ------------------------------------------------------------------------------------
def make_runner(table):
    calls = []

    def run(cmd):
        calls.append(list(cmd))
        return table(list(cmd))

    run.calls = calls
    return run


def pacman_table(missing, known):
    def t(cmd):
        if cmd[:2] == ["pacman", "-T"]:
            return Result(127 if missing else 0, "\n".join(missing) + "\n")
        if cmd[:2] == ["pacman", "-Si"]:
            name = cmd[-1]
            return Result(0, f"Name : {name}\nDownload Size  : 10.00 MiB\n") if name in known else Result(1, "", "error: not found")
        return Result(0, "installed\n")

    return t


@pytest.fixture
def tier_dir(tmp_path):
    d = tmp_path / "tiers"
    d.mkdir()
    (d / "security-heavy.txt").write_text("# heavy\nfoo\nbar  # inline\n\n")
    return d


def test_tier_parsing_and_name_validation(tier_dir):
    assert tools.read_tier(tier_dir, "security-heavy") == ["foo", "bar"]
    with pytest.raises(ValueError):
        tools.read_tier(tier_dir, "../etc")
    with pytest.raises(FileNotFoundError):
        tools.read_tier(tier_dir, "nope")


def test_install_needs_exact_phrase(tier_dir):
    run = make_runner(pacman_table(["foo"], {"foo"}))
    r = tools.install(tier_dir, "security-heavy", confirm="yes", run=run, free=10**12)
    assert r.returncode == 2 and not any(c[:2] == ["pacman", "-S"] for c in run.calls)


def test_install_refuses_unknown_packages_and_low_space(tier_dir):
    run = make_runner(pacman_table(["foo", "bar"], {"foo"}))
    r = tools.install(tier_dir, "security-heavy", confirm="install security-heavy", run=run, free=10**12)
    assert r.returncode == 1 and "bar" in r.stderr
    run = make_runner(pacman_table(["foo"], {"foo"}))
    r = tools.install(tier_dir, "security-heavy", confirm="install security-heavy", run=run, free=1000)
    assert r.returncode == 1 and "space" in r.stderr


def test_install_runs_pacman_with_needed_and_double_dash(tier_dir):
    run = make_runner(pacman_table(["foo"], {"foo"}))
    tools.install(tier_dir, "security-heavy", confirm="install security-heavy", run=run, free=10**12)
    assert run.calls[-1] == ["pacman", "-S", "--needed", "--noconfirm", "--", "foo"]


def test_repo_tiers_parse_and_download_size(repo):
    tiers = repo / "packages" / "tiers"
    assert "security-heavy" in tools.list_tiers(tiers)
    assert tools.parse_size("1.50 GiB") == int(1.5 * 1024**3)


# ---- store ------------------------------------------------------------------------------------
def test_store_comes_only_from_pacman_output_and_empty_is_explained():
    run = make_runner(lambda c: Result(0, "extra htop 3.3-1 [installed]\nextra btop 1.3-1\n"))
    assert [i["name"] for i in store.search("top", run)] == ["htop", "btop"]
    assert store.search("top", run)[0]["installed"] is True
    empty = make_runner(lambda c: Result(1, "", "no db"))
    assert store.search("x", empty) == [] and "empty" in store.empty_state([])
    with pytest.raises(ValueError):
        store.info("bad name; rm", run)


# ---- government -------------------------------------------------------------------------------
def test_government_requires_provenance_and_stores_hash(tmp_path):
    now = lambda: datetime(2026, 12, 22, 10, 0, 0, tzinfo=timezone.utc)
    reg = government.Registry(tmp_path, fetch=lambda url: b"dados publicos", now=now)
    with pytest.raises(government.SourceError):
        reg.add("a1", publisher="", url="https://dados.example.gov/x", terms="CC-BY")
    with pytest.raises(government.SourceError):
        reg.add("a1", publisher="Org", url="https://dados.example.gov/x", terms=" ")
    for bad in ("http://dados.example.gov/x", "https://user:pw@dados.example.gov/x", "file:///etc/passwd"):
        with pytest.raises(government.SourceError):
            reg.add("a1", publisher="Org", url=bad, terms="CC-BY")
    reg.add("a1", publisher="Org", url="https://dados.example.gov/x", terms="CC-BY")
    with pytest.raises(government.SourceError):
        reg.retrieve("unknown")
    out = reg.retrieve("a1")
    prov = json.loads(out.with_suffix(".provenance.json").read_text())
    import hashlib

    assert prov["sha256"] == hashlib.sha256(b"dados publicos").hexdigest()
    assert prov["terms"] == "CC-BY" and prov["retrieved_utc"].startswith("2026-12-22")
    assert oct(out.stat().st_mode & 0o777) == "0o440"


# ---- intelligence -----------------------------------------------------------------------------
def test_intelligence_review_gate_and_refusals(tmp_path):
    c = intelligence.Case(tmp_path, "case-1")
    with pytest.raises(intelligence.CaseError):
        c.add("ana", "person-tracking", "x", "https://a.example/b", "low")
    with pytest.raises(intelligence.CaseError):
        c.add("ana", "observation", "Matched by facial recognition", "https://a.example/b", "low")
    with pytest.raises(intelligence.CaseError):
        c.add("ana", "observation", "text", "  ", "low")
    n = c.add("ana", "document", "Company registry lists the entity", "https://registry.example/x", "medium")
    with pytest.raises(intelligence.CaseError):
        c.export()
    with pytest.raises(intelligence.CaseError):
        c.review("ana", n)
    c.review("bia", n)
    assert "reviewed by bia" in c.export()
    with pytest.raises(intelligence.CaseError):
        intelligence.Case(tmp_path, "../x")


# ---- forensics --------------------------------------------------------------------------------
def test_forensics_acquire_hash_chain_and_tamper_detection(tmp_path):
    src = tmp_path / "disk.img"
    src.write_bytes(b"evidence" * 1000)
    before = src.read_bytes()
    base = tmp_path / "state"
    dest = forensics.acquire(base, src, "ana", "c1")
    assert src.read_bytes() == before and dest.read_bytes() == before
    assert oct(dest.stat().st_mode & 0o777) == "0o440"
    with pytest.raises(FileExistsError):
        forensics.acquire(base, src, "ana", "c1")
    rel = str(dest.relative_to(base))
    assert forensics.verify_item(base, rel)
    assert forensics.Custody(base).verify()[0]
    dest.chmod(0o640)
    dest.write_bytes(b"changed")
    assert not forensics.verify_item(base, rel)
    log = base / "custody.jsonl"
    log.write_text(log.read_text().replace('"ana"', '"mallory"'))
    assert not forensics.Custody(base).verify()[0]


# ---- industrial -------------------------------------------------------------------------------
def modbus_pcap(path, frames):
    out = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    for src, dst, fc in frames:
        pdu = struct.pack(">HHHBB", 1, 0, 6, 1, fc) + b"\x00\x01\x00\x01"
        tcp = struct.pack(">HHIIBBHHH", 40000, 502, 0, 0, 5 << 4, 0x18, 8192, 0, 0) + pdu
        ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(tcp), 0, 0, 64, 6, 0, bytes(src), bytes(dst))
        pkt = b"\x00" * 12 + b"\x08\x00" + ip + tcp
        out += struct.pack("<IIII", 0, 0, len(pkt), len(pkt)) + pkt
    path.write_bytes(out)


def test_industrial_flags_writes_and_has_no_transmit_code(tmp_path):
    p = tmp_path / "c.pcap"
    modbus_pcap(p, [((10, 0, 0, 5), (10, 0, 0, 9), 3), ((10, 0, 0, 5), (10, 0, 0, 9), 6), ((10, 0, 0, 7), (10, 0, 0, 9), 16)])
    r = industrial.analyze(p)
    assert r["functions"] == {"read holding registers": 1, "write single register": 1, "write multiple registers": 1}
    assert [w["src"] for w in r["writes"]] == ["10.0.0.5", "10.0.0.7"]
    bad = tmp_path / "x.pcap"
    bad.write_bytes(b"not a pcap at all, definitely not" * 2)
    with pytest.raises(ValueError):
        industrial.analyze(bad)


@pytest.mark.parametrize("name", ["industrial", "gnss", "soc", "intelligence", "forensics"])
def test_passive_modules_import_no_network_or_process_modules(name):
    tree = ast.parse((SRC / f"{name}.py").read_text())
    imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not imported & {"socket", "subprocess", "urllib", "http", "serial", "ssl", "requests"}, imported


# ---- gnss -------------------------------------------------------------------------------------
def nmea(body):
    c = 0
    for ch in body:
        c ^= ord(ch)
    return f"${body}*{c:02X}"


def gga(t, lat, lon, q=1, sats=8):
    return nmea(f"GPGGA,{t},{lat},N,{lon},E,{q},{sats:02d},0.9,100.0,M,0.0,M,,")


def test_gnss_checksum_and_anomalies(tmp_path):
    assert gnss.checksum_ok(gga("120000", "4807.038", "01131.000"))
    assert not gnss.checksum_ok(gga("120000", "4807.038", "01131.000").replace("4807", "4808"))
    f = tmp_path / "n.nmea"
    f.write_text("\n".join([gga("120000", "4807.038", "01131.000"), gga("120001", "4807.040", "01131.001", sats=5), gga("120002", "5007.000", "01131.001"), gga("120001", "5007.000", "01131.001"), "$GPGGA,garbage*00"]))
    r = gnss.analyze(f)
    assert r["fixes"] == 4 and r["sentences_bad_checksum"] == 1 and r["min_satellites"] == 5
    assert any("implausible jump" in a for a in r["anomalies"]) and any("time did not advance" in a for a in r["anomalies"])


def test_gnss_clean_track_has_no_anomalies(tmp_path):
    f = tmp_path / "ok.nmea"
    f.write_text("\n".join(gga(f"1200{s:02d}", f"4807.{38 + s * 2:03d}", "01131.000") for s in range(5)))
    assert gnss.analyze(f)["anomalies"] == []


# ---- soc --------------------------------------------------------------------------------------
def test_soc_detects_bruteforce_and_never_invents(tmp_path):
    assert "error" in soc.analyze_auth(tmp_path / "missing.log")
    lines = [f"Dec 22 10:00:{i:02d} h sshd[1]: Failed password for root from 203.0.113.9 port {2000 + i} ssh2" for i in range(6)]
    lines += ["Dec 22 10:01:00 h sshd[1]: Failed password for invalid user bob from 198.51.100.4 port 1 ssh2", "Dec 22 10:02:00 h sshd[1]: Accepted password for root from 203.0.113.9 port 9 ssh2"]
    f = tmp_path / "auth.log"
    f.write_text("\n".join(lines))
    r = soc.analyze_auth(f)
    assert [a["ip"] for a in r["brute_force_suspects"]] == ["203.0.113.9"]
    assert r["success_after_many_failures"][0]["prior_failures"] == 6
    empty = tmp_path / "empty.log"
    empty.write_text("")
    assert soc.analyze_auth(empty)["brute_force_suspects"] == []


# ---- labs -------------------------------------------------------------------------------------
@pytest.mark.skipif(shutil.which("nft") is None, reason="nft not installed")
def test_lab_ruleset_is_valid_nft(tmp_path):
    f = tmp_path / "r.nft"
    f.write_text(labs.ruleset())
    r = subprocess.run(["nft", "-c", "-f", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_lab_ruleset_drops_everything_but_loopback():
    rs = labs.ruleset()
    assert rs.count("policy drop") == 3 and "accept" in rs and rs.count("accept") == 2


def test_lab_isolation_check():
    def table(routes, links):
        def t(cmd):
            return Result(0, routes if "route" in cmd else links)

        return t

    lo = "1: lo: <LOOPBACK> mtu 65536\n"
    assert labs.check_isolation("a", make_runner(table("", lo)))[0]
    assert not labs.check_isolation("a", make_runner(table("default via 10.0.0.1 dev e0\n", lo)))[0]
    assert not labs.check_isolation("a", make_runner(table("", lo + "2: veth0: <UP>\n")))[0]
    assert not labs.check_isolation("a", make_runner(lambda c: Result(1)))[0]
    with pytest.raises(ValueError):
        labs.plan_up("../x")


# ---- gaming / ai ------------------------------------------------------------------------------
def test_gaming_reports_only_observed_results():
    rep = gaming.report(make_runner(lambda c: Result(0) if "steam" in c else Result(1, "", "not found")))
    assert {r["check"]: r["ok"] for r in rep}["steam available in repositories"] is True
    assert not all(r["ok"] for r in rep) and "No compatibility is promised" in gaming.DISCLAIMER


# ---- CLI --------------------------------------------------------------------------------------
def test_cli_paths(tmp_path, capsys):
    s = ["--state", str(tmp_path)]
    assert ops.main(s + ["ai"]) == 0 and "NOT INSTALLED" in capsys.readouterr().out
    assert ops.main(s + ["gov", "list"]) == 0 and "no sources" in capsys.readouterr().out
    assert ops.main(s + ["gov", "add", "x", "--publisher", "P", "--url", "http://x.example", "--terms", "T"]) == 2
    assert ops.main(s + ["soc", str(tmp_path / "none.log")]) == 0
    assert ops.main(s + ["intel", "add", "c1", "--kind", "bogus", "--text", "t", "--source", "s", "--confidence", "low"]) == 2
    capsys.readouterr()
    assert ops.main(s + ["lab", "up", "demo"]) == 0
    assert "dry run" in capsys.readouterr().out
    assert ops.main(s + ["forensics", "verify-log"]) == 0


def test_launcher_and_permissions(repo):
    launcher = repo / "modules" / "airootfs" / "usr" / "bin" / "nightmare-ops"
    assert launcher.read_text().startswith("#!/usr/bin/python3 -I")
    assert "/usr/bin/nightmare-ops 0:0:755" in (repo / "modules" / "airootfs" / "permissions.txt").read_text()


def test_assembled_profile_ships_modules_package_and_tiers(tmp_path, repo):
    from nightmare_build import profile

    out = tmp_path / "out"
    out.mkdir()
    n = profile.install_python_packages(repo, out)
    base = out / profile.PYTHON_PACKAGE_DEST
    assert (base / "nightmare_modules" / "ops.py").is_file() and (base / "nightmare_identity" / "cli.py").is_file() and n > 10
    assert "modules" in profile.LAYERS
