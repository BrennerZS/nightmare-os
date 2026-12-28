"""Native app windows: in-memory bridge, Arsenal password gate, first owner claim."""

from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path

REPO = Path(__file__).parents[2]
for layer in ("desktop", "store", "identity"):
    sys.path.insert(0, str(REPO / layer / "src"))

from nightmare_app.bridge import handle  # noqa: E402
from nightmare_identity import consolegui  # noqa: E402
from nightmare_store import access, webui  # noqa: E402
from nightmare_store.catalog import Catalog  # noqa: E402


def call(srv, tok, path, body=None, method=None):
    status, hdr, out = handle(srv.RequestHandlerClass, method or ("POST" if body is not None else "GET"), f"/{tok}/{path}",
                              {"X-Nightmare": "1", "Origin": "nightmare://app"}, json.dumps(body).encode() if body is not None else b"")
    return status, out


def use_password(monkeypatch, tmp_path, password):
    salt = b"0123456789abcdef"
    cfg = tmp_path / "access.json"
    cfg.write_text(json.dumps({"security_tools": "on-request", "arsenal": {
        "salt": salt.hex(), "iterations": 1000, "hash": hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 1000).hex()}}))
    monkeypatch.setattr(access, "CONFIG", cfg)
    monkeypatch.setattr(access, "GRANT", tmp_path / "grant")


def test_arsenal_answers_nothing_before_the_password(tmp_path, monkeypatch):
    use_password(monkeypatch, tmp_path, "open-me")
    saved = []
    srv, tok = webui.make_server(Catalog([], {}), arsenal=True, installed=set(), admin_unlock=lambda p: saved.append(p) or True)
    srv.server_close()
    assert b'type="password"' in call(srv, tok, "")[1]
    assert call(srv, tok, "api/meta")[0] == 403
    assert call(srv, tok, "api/job/install", {"names": ["nmap"], "confirm": True})[0] == 403
    assert call(srv, tok, "api/arsenal", {"password": "wrong"})[0] == 403
    assert not saved
    assert call(srv, tok, "api/arsenal", {"password": "open-me"})[0] == 200
    assert call(srv, tok, "api/meta")[0] == 200 and saved == ["open-me"]


def test_password_releases_the_tools_and_is_not_stored(tmp_path, monkeypatch):
    use_password(monkeypatch, tmp_path, "open-me")
    assert access.locked(["blackarch"])
    access.unlock("open-me")
    assert not access.locked(["blackarch"])
    assert "open-me" not in (tmp_path / "grant").read_text()


def test_shipped_image_holds_only_a_hash():
    cfg = json.loads((REPO / "store/airootfs/etc/nightmare/access.json").read_text())
    assert set(cfg["arsenal"]) == {"salt", "iterations", "hash"} and cfg["arsenal"]["iterations"] >= 600_000


def test_owner_app_claims_through_the_admin_command_only():
    calls = []
    srv, tok = consolegui.make_server(admin=lambda args, stdin: calls.append((args, stdin)) or {"ok": True})
    srv.server_close()
    assert b'name="password"' in call(srv, tok, "")[1]
    assert call(srv, tok, "api/claim", {"name": "ana"})[0] == 200
    assert calls[0][0] == ["claim"] and "ana" in calls[0][1]
    assert call(srv, tok, "api/anything", {})[0] == 404
