import hashlib
import io
import json
import lzma
import tarfile
from pathlib import Path

import pytest

from nightmare_store import fetch, github, jobs, kali
from nightmare_store.catalog import Catalog
from nightmare_store.plan import make_plan, run_plan


def _ar(members: dict[str, bytes]) -> bytes:
    out = b"!<arch>\n"
    for n, b in members.items():
        out += f"{n:<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(b):<10}`\n".encode() + b + (b"\n" if len(b) & 1 else b"")
    return out


def _deb(files: dict[str, bytes], extra=None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for name, data in files.items():
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            ti.mode = 0o4755
            tf.addfile(ti, io.BytesIO(data))
        for ti, data in extra or []:
            tf.addfile(ti, io.BytesIO(data) if data is not None else None)
    return _ar({"debian-binary": b"2.0\n", "data.tar.xz": lzma.compress(buf.getvalue())})


def _fetcher(deb: bytes, sha: str | None = None):
    idx = f"Package: demo\nVersion: 1.0\nFilename: pool/d/demo/demo.deb\nSHA256: {sha or hashlib.sha256(deb).hexdigest()}\nDepends: libfoo1\n\n"

    def f(url: str, cap: int) -> bytes:
        return lzma.compress(idx.encode()) if url == kali.INDEX else deb
    return f


def test_kali_install_extracts_into_home_and_strips_setuid(tmp_path):
    log = []
    code = kali.install("demo", tmp_path, _fetcher(_deb({"./usr/bin/demo": b"#!/bin/sh\necho hi\n"})), log.append)
    assert code == 0
    exe = tmp_path / ".local/opt/nightmare-kali/demo/usr/bin/demo"
    assert exe.is_file() and not exe.stat().st_mode & 0o4000
    launcher = (tmp_path / ".local/bin/demo").read_text()
    assert "nightmare-kali launcher" in launcher and str(exe) in launcher
    assert any("libfoo1" in line for line in log)


def test_kali_refuses_wrong_hash_and_path_traversal(tmp_path):
    assert kali.install("demo", tmp_path, _fetcher(_deb({"./usr/bin/demo": b"x"}), sha="0" * 64), lambda m: None) == 3
    assert not (tmp_path / ".local/opt").exists()
    evil = _deb({"../../escape": b"x"})
    with pytest.raises(kali.KaliError):
        kali.install("demo", tmp_path, _fetcher(evil), lambda m: None)
    assert not (tmp_path.parent / "escape").exists()


def test_kali_skips_symlink_that_leaves_the_prefix(tmp_path):
    ti = tarfile.TarInfo("usr/bin/link")
    ti.type = tarfile.SYMTYPE
    ti.linkname = "../../../../../etc/passwd"
    deb = _deb({"usr/bin/ok": b"x"}, extra=[(ti, None)])
    assert kali.install("demo", tmp_path, _fetcher(deb), lambda m: None) == 0
    assert not (tmp_path / ".local/opt/nightmare-kali/demo/usr/bin/link").is_symlink()


def test_download_caps_size_and_cleans_partial(tmp_path):
    class R(io.BytesIO):
        headers = {}
        def __enter__(self): return self
        def __exit__(self, *a): return False
    with pytest.raises(fetch.DownloadError):
        fetch.download("https://x/y", tmp_path / "f", 10, open_url=lambda u: R(b"a" * 100))
    assert not list(tmp_path.iterdir())
    n, sha = fetch.download("https://x/y", tmp_path / "f", 1000, open_url=lambda u: R(b"abc"))
    assert n == 3 and sha == hashlib.sha256(b"abc").hexdigest()
    with pytest.raises(fetch.DownloadError):
        fetch.download("http://x/y", tmp_path / "g", 10)


def test_latest_release_keeps_only_assets_of_that_repo():
    pre = "https://github.com/o/r/releases/download/v1/"
    data = {"tag_name": "v1", "assets": [{"name": "a.tar.gz", "size": 5, "browser_download_url": pre + "a.tar.gz"},
                                         {"name": "evil", "size": 5, "browser_download_url": "https://evil.example/x"}]}
    rel = github.latest_release("o/r", fetch=lambda u: json.dumps(data).encode())
    assert [a["name"] for a in rel["assets"]] == ["a.tar.gz"]
    assert github.safe_filename("../../.bashrc") == "bashrc"


def test_job_collects_output_and_code():
    jm = jobs.JobManager()
    j = jm.start("t", lambda emit: (emit("a"), emit("b"), 0)[2], sync=True)
    v = j.view()
    assert v["lines"] == ["a", "b"] and v["done"] and v["code"] == 0
    bad = jm.start("t", lambda emit: 1 / 0, sync=True)
    assert bad.code == 1 and "erro" in bad.view()["lines"][0]


def test_refresh_prepares_keyring_and_databases_before_install(tmp_path):
    cat = Catalog.load(Path(__file__).resolve().parents[2] / "store/airootfs/usr/share/nightmare/store")
    plan = make_plan(cat, ["nmap"])
    seen = []
    assert run_plan(plan, True, runner=lambda c: seen.append(c) or 0, hist=tmp_path / "h", refresh=True, noconfirm=True, keyring_ready=False) == 0
    assert seen[0] == ["pacman-key", "--init"] and ["pacman", "-Sy", "--noconfirm"] in seen
    assert seen[-1][:4] == ["pacman", "-S", "--needed", "--noconfirm"]
    seen.clear()
    assert run_plan(plan, True, runner=lambda c: seen.append(c) or (5 if "-Sy" in c else 0), hist=tmp_path / "h2", refresh=True, keyring_ready=True) == 5
    assert len(seen) == 1  # install never runs after a failed database sync
