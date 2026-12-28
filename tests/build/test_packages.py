from __future__ import annotations

import json
import re
import shutil

import pytest

from nightmare_build import packages as pk


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_parse_strips_comments_and_blank_lines(tmp_path):
    f = write(tmp_path / "t.txt", "# header\n\nbase   # trailing\nlinux\n  nano  \n")
    assert pk.parse_package_file(f) == ["base", "linux", "nano"]


@pytest.mark.parametrize("bad", ["Bad Name", "-lead", "UPPER", "a b", "x;rm", "$(id)", "a/b"])
def test_parse_rejects_invalid_names(tmp_path, bad):
    with pytest.raises(pk.PackageListError):
        pk.parse_package_file(write(tmp_path / "t.txt", bad + "\n"))


def test_parse_rejects_duplicates(tmp_path):
    with pytest.raises(pk.PackageListError, match="duplicate"):
        pk.parse_package_file(write(tmp_path / "t.txt", "a\nb\na\n"))


def test_valid_special_names(tmp_path):
    names = ["memtest86+", "linux-firmware-marvell", "python-pip", "usb_modeswitch", "libfido2", "gcc-libs"]
    assert pk.parse_package_file(write(tmp_path / "t.txt", "\n".join(names))) == names


def make_tiers(tmp_path):
    tiers = tmp_path / "tiers"
    write(tiers / "base.txt", "base\nlinux\n")
    write(tiers / "extra.txt", "nmap\n")
    write(tiers / "heavy.txt", "ghidra\n")
    return tiers


def test_compose_puts_base_first_and_dedups_tier_names(tmp_path):
    tiers = make_tiers(tmp_path)
    comp = pk.compose(tiers, ["extra", "base", "extra"])
    assert comp.tiers == ("base", "extra")
    assert comp.packages == ["base", "linux", "nmap"]
    text = comp.render("hello\nworld")
    assert text.startswith("# hello\n# world\n")
    assert "# ---- tier: extra (1 packages) ----" in text
    # archiso only supports whole-line comments
    assert all("#" not in line or line.startswith("#") for line in text.splitlines())


def test_compose_unknown_tier(tmp_path):
    with pytest.raises(pk.PackageListError, match="unknown tier"):
        pk.compose(make_tiers(tmp_path), ["nope"])


def test_compose_cross_tier_duplicate(tmp_path):
    tiers = make_tiers(tmp_path)
    write(tiers / "extra.txt", "nmap\nlinux\n")
    with pytest.raises(pk.PackageListError, match="both tier"):
        pk.compose(tiers, ["extra"])


def test_compose_mandatory_and_forbidden(tmp_path):
    tiers = make_tiers(tmp_path)
    with pytest.raises(pk.PackageListError, match="mandatory"):
        pk.compose(tiers, [], mandatory=["grub"])
    pats = [re.compile(r"^ghid", re.I)]
    with pytest.raises(pk.PackageListError, match="forbidden"):
        pk.compose(tiers, ["heavy"], forbidden=pats)
    assert pk.compose(tiers, ["extra"], forbidden=pats).packages[-1] == "nmap"


def test_load_patterns_rejects_bad_regex(tmp_path):
    with pytest.raises(pk.PackageListError, match="bad regex"):
        pk.load_patterns(write(tmp_path / "p.txt", "(unclosed\n"))


# ---- the real repository ------------------------------------------------------------------


def test_real_repository_is_consistent(repo):
    assert pk.check_repository(repo) == []


def test_default_tiers_compose_and_exclude_heavy(repo):
    comp = pk.compose(
        repo / "packages" / "tiers",
        ["security-core", "development-core"],
        mandatory=pk.parse_package_file(repo / "packages" / "mandatory.txt"),
        forbidden=pk.load_patterns(repo / "packages" / "forbidden-ai.txt"),
    )
    heavy = set(pk.parse_package_file(repo / "packages" / "tiers" / "security-heavy.txt"))
    assert not heavy & set(comp.packages)
    for name in ("burpsuite", "autopsy", "nuclei"):  # ghidra, zaproxy and hashcat ship by owner decision (2026-12-28)
        assert name not in comp.packages


@pytest.mark.parametrize(
    "name",
    ["ollama", "llama.cpp", "llama-cpp", "python-torch", "pytorch", "tensorflow", "onnxruntime", "whisper.cpp", "vllm", "open-webui", "gpt4all", "stable-diffusion-webui"],
)
def test_forbidden_ai_patterns_catch_runtimes(repo, name):
    patterns = pk.load_patterns(repo / "packages" / "forbidden-ai.txt")
    assert any(p.search(name) for p in patterns)


@pytest.mark.parametrize("name", ["python", "python-pip", "nodejs", "gcc", "nmap", "ghidra", "tmux"])
def test_forbidden_ai_patterns_do_not_hit_normal_packages(repo, name):
    patterns = pk.load_patterns(repo / "packages" / "forbidden-ai.txt")
    assert not any(p.search(name) for p in patterns)


def copy_pkgs(repo, tmp_path):
    shutil.copytree(repo / "packages", tmp_path / "packages")
    return tmp_path


def test_check_repository_catches_problems(repo, tmp_path):
    root = copy_pkgs(repo, tmp_path)
    # an AI runtime sneaks into a tier
    with open(root / "packages" / "tiers" / "development-core.txt", "a", encoding="utf-8") as fh:
        fh.write("ollama\n")
    errors = pk.check_repository(root)
    assert any("forbidden AI-runtime package 'ollama'" in e for e in errors)
    assert any("ollama" in e and "no manifest entry" in e for e in errors)


def test_check_repository_manifest_rules(repo, tmp_path):
    root = copy_pkgs(repo, tmp_path)
    manifest = json.loads((root / "packages" / "manifest.json").read_text(encoding="utf-8"))
    manifest["tools"][0]["evidence"] = ""
    manifest["tools"][1]["membership"] = "trust-me"
    manifest["tools"][2]["origin"] = "pirate"
    manifest["tools"].append(dict(manifest["tools"][3]))
    (root / "packages" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    errors = "\n".join(pk.check_repository(root))
    assert "missing field 'evidence'" in errors
    assert "membership must be one of" in errors
    assert "origin must be one of" in errors
    assert "duplicate entry" in errors


def test_check_repository_mandatory_must_be_in_base(repo, tmp_path):
    root = copy_pkgs(repo, tmp_path)
    with open(root / "packages" / "mandatory.txt", "a", encoding="utf-8") as fh:
        fh.write("nmap\n")
    assert any("mandatory package 'nmap' must be in tier 'base'" in e for e in pk.check_repository(root))


def test_manifest_has_evidence_and_no_invented_certainty(repo):
    tools = pk.load_manifest(repo / "packages" / "manifest.json")
    assert len(tools) > 40
    for t in tools:
        assert t["evidence"].strip()
        if t["membership"] == "unverified":
            assert "not verified" in t["evidence"]
        if t["origin"] == "blackarch":
            assert t["membership"] == "primary-source"
