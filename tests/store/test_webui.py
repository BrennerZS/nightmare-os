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
