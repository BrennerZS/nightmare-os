"""Graphical store (local web view). Loopback only, one random token per start.

The page never installs anything by itself. Buttons open a terminal that runs `nightmare-store install ...`
or `nightmare-store github clone ...`, where the typed confirmation and the sudo password happen.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from . import github
from .catalog import Catalog
from .plan import make_plan

MAX_BODY = 20_000
PAGE_SIZE = 48


def default_launcher(argv: list[str]) -> bool:
    term = shutil.which("konsole")
    if not term:
        return False
    cmd = [term, "--profile", "Nightmare", "-e", *argv]
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
    return True


def installed_set(runner: Callable[[], str] | None = None) -> set[str]:
    try:
        out = runner() if runner else subprocess.run(["pacman", "-Qq"], capture_output=True, text=True, timeout=20, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(out.split())


def make_server(cat: Catalog, port: int = 0, token: str | None = None, launcher: Callable[[list[str]], bool] | None = None,
                gh_fetch: Callable[[str], bytes] | None = None, installed: set[str] | None = None) -> tuple[ThreadingHTTPServer, str]:
    tok = token or secrets.token_urlsafe(24)
    launch = launcher or default_launcher
    have = installed if installed is not None else installed_set()

    def card(e) -> dict:
        d = e.to_dict()
        d["installed"] = e.name in have
        return {k: d[k] for k in ("name", "version", "desc", "categories", "sources", "status", "installable", "offensive", "in_kali", "url", "installed")}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            return

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json")

        def _route(self):
            host = (self.headers.get("Host") or "").split(":")[0]
            parts = urlsplit(self.path)
            segs = parts.path.strip("/").split("/")
            if host not in ("127.0.0.1", "localhost") or not segs or not secrets.compare_digest(segs[0], tok):
                return None
            return segs[1:], parse_qs(parts.query)

        def do_GET(self):  # noqa: N802
            r = self._route()
            if r is None:
                return self._send(404, b"not found", "text/plain")
            segs, q = r
            one = lambda k, d="": (q.get(k) or [d])[0]  # noqa: E731
            if not segs:
                return self._send(200, PAGE.encode(), "text/html; charset=utf-8")
            if segs == ["api", "search"]:
                try:
                    off = max(0, int(one("offset", "0")))
                except ValueError:
                    off = 0
                rows = cat.search(one("q")[:100], one("category")[:60], "", one("source")[:20], 0)
                if one("only") == "installable":
                    rows = [e for e in rows if e.installable]
                return self._json({"total": len(rows), "items": [card(e) for e in rows[off:off + PAGE_SIZE]]})
            if segs == ["api", "meta"]:
                by: dict[str, int] = {}
                for e in cat.entries:
                    by[e.status] = by.get(e.status, 0) + 1
                return self._json({"total": len(cat.entries), "status": by, "categories": cat.categories(),
                                   "collections": {k: len(v) for k, v in cat.collections().items()}, "provenance": cat.meta})
            if segs == ["api", "collection"]:
                names = cat.collections().get(one("name"), [])
                return self._json({"name": one("name"), "count": len(names), "names": names})
            if segs == ["api", "github"]:
                try:
                    items = github.search(one("q"), one("sort", "stars"), 1, gh_fetch)
                except github.GithubError as exc:
                    return self._json({"error": str(exc)}, 502)
                return self._json({"items": items, "notice": github.NOTICE})
            return self._send(404, b"not found", "text/plain")

        def do_POST(self):  # noqa: N802
            r = self._route()
            if r is None or self.headers.get("X-Nightmare") != "1":
                return self._send(404, b"not found", "text/plain")
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).hostname not in ("127.0.0.1", "localhost"):
                return self._send(403, b"forbidden", "text/plain")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(min(n, MAX_BODY)) or b"{}") if 0 < n <= MAX_BODY else {}
            except ValueError:
                return self._json({"error": "json invalido"}, 400)
            segs = r[0]
            if segs == ["api", "plan"]:
                plan = make_plan(cat, [str(x) for x in body.get("names", [])][:400])
                return self._json({"install": plan.install, "skipped": plan.skipped, "notices": plan.notices, "large": plan.large})
            if segs == ["api", "install"]:
                plan = make_plan(cat, [str(x) for x in body.get("names", [])][:400])
                if not plan.install or plan.large:
                    return self._json({"error": "nada instalavel neste plano (ou plano grande demais para a tela)", "skipped": plan.skipped}, 400)
                ok = launch(["nightmare-store", "install", *plan.install])
                return self._json({"opened": ok, "install": plan.install})
            if segs == ["api", "clone"]:
                name = str(body.get("full_name", ""))
                if not github.valid_full_name(name):
                    return self._json({"error": "repositorio invalido"}, 400)
                ok = launch(["nightmare-store", "github", "clone", name])
                return self._json({"opened": ok})
            return self._send(404, b"not found", "text/plain")

    return ThreadingHTTPServer(("127.0.0.1", port), Handler), tok


def serve(cat: Catalog, port: int = 0, open_browser: bool = True) -> int:
    srv, tok = make_server(cat, port=port)
    url = f"http://127.0.0.1:{srv.server_address[1]}/{tok}/"
    print(f"Loja Nightmare em {url}\nCtrl+C encerra. Acessivel apenas neste computador.")
    if open_browser:
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


PAGE = (open(os.path.join(os.path.dirname(__file__), "page.html"), encoding="utf-8").read()
        if os.path.exists(os.path.join(os.path.dirname(__file__), "page.html")) else "")
if not PAGE:  # pragma: no cover
    print("page.html missing", file=sys.stderr)
