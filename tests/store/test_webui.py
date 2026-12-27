import json
import threading
import urllib.error
import urllib.request

import pytest

from nightmare_store import github
from nightmare_store.catalog import Catalog
from nightmare_store.webui import make_server


def _cat(tmp_path):
    (tmp_path / "blackarch.json").write_text(json.dumps({"tools": [
        {"name": "aircrack-ng", "desc": "wifi audit", "status": "ok", "categories": ["Wireless"], "groups": ["blackarch-wireless"], "origin": "blackarch", "version": "1-1"},
        {"name": "nmap", "desc": "scanner", "status": "ok", "categories": ["Scanners"], "groups": [], "origin": "blackarch", "version": "7-1"},
        {"name": "old-tool", "desc": "py2", "status": "python2-eol", "categories": [], "groups": [], "origin": "blackarch", "version": "1-1"}]}), encoding="utf-8")
    return Catalog.load(tmp_path)


@pytest.fixture
def srv(tmp_path):
    calls = []
    s, tok = make_server(_cat(tmp_path), launcher=lambda argv: calls.append(argv) or True, installed={"nmap"},
                         gh_fetch=lambda url: json.dumps({"items": [{"full_name": "a/b", "description": "x", "stargazers_count": 3, "license": {"spdx_id": "MIT"}, "pushed_at": "2026-01-02T00:00:00Z"}, {"full_name": "../evil", "description": ""}]}).encode())
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}/{tok}", calls, tok, s
    s.shutdown()


def req(url, body=None, headers=None):
    r = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers or {})
    return urllib.request.urlopen(r)  # noqa: S310


def test_token_and_host_are_required(srv):
    base, _, tok, s = srv
    with pytest.raises(urllib.error.HTTPError) as e:
        req(f"http://127.0.0.1:{s.server_address[1]}/wrong/api/meta")
    assert e.value.code == 404
    assert b"Loja Nightmare" in req(base + "/").read()


def test_search_marks_installed_and_offensive(srv):
    d = json.load(req(srv[0] + "/api/search?q="))
    by = {i["name"]: i for i in d["items"]}
    assert by["nmap"]["installed"] is True and by["aircrack-ng"]["offensive"] is True and by["old-tool"]["installable"] is False


def test_install_needs_header_and_only_valid_names(srv):
    base, calls, *_ = srv
    with pytest.raises(urllib.error.HTTPError):
        req(base + "/api/install", {"names": ["nmap"]})
    out = json.load(req(base + "/api/install", {"names": ["aircrack-ng", "old-tool", "x; rm -rf /"]}, {"X-Nightmare": "1"}))
    assert out["install"] == ["aircrack-ng"]
    assert calls == [["nightmare-store", "install", "aircrack-ng"]]  # terminal does the confirmation


def test_install_refuses_when_nothing_is_installable(srv):
    with pytest.raises(urllib.error.HTTPError) as e:
        req(srv[0] + "/api/install", {"names": ["old-tool"]}, {"X-Nightmare": "1"})
    assert e.value.code == 400 and not srv[1]


def test_foreign_origin_is_rejected(srv):
    with pytest.raises(urllib.error.HTTPError) as e:
        req(srv[0] + "/api/plan", {"names": ["nmap"]}, {"X-Nightmare": "1", "Origin": "https://evil.example"})
    assert e.value.code == 403


def test_github_filters_bad_names_and_clone_is_validated(srv):
    base, calls, *_ = srv
    d = json.load(req(base + "/api/github?q=wifi"))
    assert [r["full_name"] for r in d["items"]] == ["a/b"]
    with pytest.raises(urllib.error.HTTPError):
        req(base + "/api/clone", {"full_name": "a/b; id"}, {"X-Nightmare": "1"})
    assert json.load(req(base + "/api/clone", {"full_name": "a/b"}, {"X-Nightmare": "1"}))["opened"] is True
    assert calls[-1] == ["nightmare-store", "github", "clone", "a/b"]


def test_clone_command_is_shallow_and_uses_https():
    cmd = github.clone_command("owner/repo", "/home/u/Projetos/github")
    assert cmd[:4] == ["git", "clone", "--depth", "1"] and cmd[-2] == "https://github.com/owner/repo"
    with pytest.raises(github.GithubError):
        github.clone_command("owner/repo;id", "/x")


def _post(base, path, body):
    return json.load(req(base + path, body, {"X-Nightmare": "1"}))


def _wait(base, jid):
    import time
    for _ in range(100):
        v = json.load(req(f"{base}/api/job?id={jid}"))
        if v["done"]:
            return v
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_job_install_needs_confirm_and_uses_pkexec(tmp_path):
    seen = []
    s, tok = make_server(_cat(tmp_path), run_cmd=lambda argv, emit, env=None: (seen.append(argv), emit("ok"), 0)[2], installed=set(), home=tmp_path)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_address[1]}/{tok}"
    try:
        with pytest.raises(urllib.error.HTTPError):
            _post(base, "/api/job/install", {"names": ["nmap"]})
        j = _post(base, "/api/job/install", {"names": ["nmap", "old-tool"], "confirm": True})
        v = _wait(base, j["job"])
        assert v["code"] == 0 and seen == [["pkexec", "/usr/bin/nightmare-store", "install", "--yes", "--refresh", "nmap"]]
        c = _post(base, "/api/job/clone", {"full_name": "a/b"})
        _wait(base, c["job"])
        assert seen[-1][:4] == ["git", "clone", "--depth", "1"] and seen[-1][-1].startswith(str(tmp_path / "Projetos/github"))
        with pytest.raises(urllib.error.HTTPError):
            _post(base, "/api/job/clone", {"full_name": "a/b;id"})
    finally:
        s.shutdown()


def test_job_release_download_and_kali(tmp_path):
    import io
    pre = "https://github.com/a/b/releases/download/v1/"
    rel = json.dumps({"tag_name": "v1", "assets": [{"name": "t.zip", "size": 3, "browser_download_url": pre + "t.zip"}]}).encode()

    class R(io.BytesIO):
        headers = {}
        def __enter__(self): return self
        def __exit__(self, *a): return False
    s, tok = make_server(_cat(tmp_path), gh_fetch=lambda u: rel, open_url=lambda u: R(b"abc"), installed=set(), home=tmp_path,
                         kali_fetch=lambda url, cap: (_ for _ in ()).throw(RuntimeError("offline")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_address[1]}/{tok}"
    try:
        assert json.load(req(base + "/api/release?full_name=a/b"))["release"]["tag"] == "v1"
        v = _wait(base, _post(base, "/api/job/release", {"full_name": "a/b", "asset": "t.zip"})["job"])
        assert v["code"] == 0 and (tmp_path / "Downloads/Nightmare/a__b/t.zip").read_bytes() == b"abc"
        with pytest.raises(urllib.error.HTTPError):
            _post(base, "/api/job/release", {"full_name": "a/b", "asset": "other.zip"})
        k = _wait(base, _post(base, "/api/job/kali", {"name": "demo"})["job"])
        assert k["code"] == 1 and "offline" in " ".join(k["lines"])
    finally:
        s.shutdown()
