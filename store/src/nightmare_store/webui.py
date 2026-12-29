"""Graphical store. Shown in its own window (``nightmare_app``); the HTTP server form is only used by tests.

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
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from pathlib import Path

from . import access, fetch as fetchmod
from . import github, kali
from .jobs import JobManager, run_process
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


def default_admin_unlock(password: str) -> bool:
    """Saves the release on this machine (asks for the administrator password once). The secret goes by stdin."""
    try:
        return subprocess.run(["pkexec", "/usr/bin/nightmare-store", "unlock", "-"], input=password + "\n", text=True,  # noqa: S603,S607
                              capture_output=True, timeout=180, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def installed_set(runner: Callable[[], str] | None = None) -> set[str]:
    try:
        out = runner() if runner else subprocess.run(["pacman", "-Qq"], capture_output=True, text=True, timeout=20, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(out.split())


def make_server(cat: Catalog, port: int = 0, token: str | None = None, launcher: Callable[[list[str]], bool] | None = None,
                gh_fetch: Callable[[str], bytes] | None = None, installed: set[str] | None = None,
                run_cmd: Callable | None = None, home: Path | None = None, open_url: Callable | None = None, kali_fetch: Callable | None = None,
                arsenal: bool = False, admin_unlock: Callable[[str], bool] | None = None) -> tuple[ThreadingHTTPServer, str]:
    tok = token or secrets.token_urlsafe(24)
    launch = launcher or default_launcher
    have = installed if installed is not None else installed_set()
    jm = JobManager()
    run = run_cmd or run_process
    home_dir = home or Path.home()
    opened = {"ok": not arsenal, "failures": 0}  # the Arsenal asks for its password at every start
    save_grant = admin_unlock or default_admin_unlock

    def _kali_fetch(url: str, cap: int) -> bytes:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            fetchmod.download(url, Path(d) / "f", cap, open_url)
            return (Path(d) / "f").read_bytes()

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
                return self._send(200, (PAGE if opened["ok"] else LOCK_PAGE).encode(), "text/html; charset=utf-8")
            if not opened["ok"]:
                return self._json({"error": "arsenal bloqueado"}, 403)
            # without the release, the store does not list the security repositories at all
            hidden = not arsenal and access.locked(["blackarch"])
            shown = (lambda e: not access.locked(e.sources)) if hidden else (lambda e: True)
            if segs == ["api", "search"]:
                try:
                    off = max(0, int(one("offset", "0")))
                except ValueError:
                    off = 0
                rows = [e for e in cat.search(one("q")[:100], one("category")[:60], "", one("source")[:20], 0) if shown(e)]
                if one("only") == "installable":
                    rows = [e for e in rows if e.installable]
                return self._json({"total": len(rows), "items": [card(e) for e in rows[off:off + PAGE_SIZE]]})
            if segs == ["api", "meta"]:
                by: dict[str, int] = {}
                for e in cat.entries:
                    by[e.status] = by.get(e.status, 0) + 1
                gated = access.locked(["blackarch"])
                nid = access.my_id()
                return self._json({"access": {"locked": gated, "id": nid, "whatsapp": access.whatsapp_url(access.config(), nid) if gated else ""},
                                   "total": len(cat.entries), "status": by, "categories": cat.categories(),
                                   "collections": {k: len(v) for k, v in cat.collections().items()}, "provenance": cat.meta})
            if segs == ["api", "collection"]:
                names = cat.collections().get(one("name"), [])
                return self._json({"name": one("name"), "count": len(names), "names": names})
            if segs == ["api", "job"]:
                j = jm.get(one("id"))
                try:
                    since = max(0, int(one("since", "0")))
                except ValueError:
                    since = 0
                return self._json(j.view(since) if j else {"error": "tarefa desconhecida"}, 200 if j else 404)
            if segs == ["api", "release"]:
                try:
                    rel = github.latest_release(one("full_name"), gh_fetch)
                except github.GithubError as exc:
                    return self._json({"error": str(exc)}, 502)
                return self._json({"release": rel})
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
            if segs == ["api", "arsenal"]:
                password = str(body.get("password", ""))[:200]
                time.sleep(min(opened["failures"], 5))  # slows down guessing
                if not access.password_ok(password):
                    opened["failures"] += 1
                    return self._json({"error": "senha incorreta"}, 403)
                opened["ok"], opened["failures"] = True, 0
                granted = not access.locked(["blackarch"]) or save_grant(password)
                return self._json({"ok": True, "installs": granted})
            if not opened["ok"]:
                return self._json({"error": "arsenal bloqueado"}, 403)
            if segs == ["api", "plan"]:
                plan = make_plan(cat, [str(x) for x in body.get("names", [])][:400])
                return self._json({"install": plan.install, "skipped": plan.skipped, "notices": plan.notices, "large": plan.large})
            if segs == ["api", "install"]:
                plan = make_plan(cat, [str(x) for x in body.get("names", [])][:400])
                if not plan.install or plan.large:
                    return self._json({"error": "nada instalavel neste plano (ou plano grande demais para a tela)", "skipped": plan.skipped}, 400)
                ok = launch(["nightmare-store", "install", *plan.install])
                return self._json({"opened": ok, "install": plan.install})
            if segs == ["api", "job", "install"]:
                plan = make_plan(cat, [str(x) for x in body.get("names", [])][:400])
                if body.get("confirm") is not True:
                    return self._json({"error": "confirmacao ausente"}, 400)
                if not plan.install or plan.large:
                    return self._json({"error": "nada instalavel neste plano (ou plano grande demais para a tela)", "skipped": plan.skipped}, 400)
                argv = ["pkexec", "/usr/bin/nightmare-store", "install", "--yes", "--refresh", *plan.install]
                j = jm.start("Instalando " + ", ".join(plan.install[:5]), lambda emit: run(argv, emit))
                return self._json({"job": j.id, "install": plan.install})
            if segs == ["api", "job", "clone"]:
                name = str(body.get("full_name", ""))
                if not github.valid_full_name(name):
                    return self._json({"error": "repositorio invalido"}, 400)
                dest = home_dir / "Projetos" / "github"
                argv = github.clone_command(name, str(dest))

                def do_clone(emit):
                    if Path(argv[-1]).exists():
                        emit(f"ja existe: {argv[-1]}")
                        return 0
                    dest.mkdir(parents=True, exist_ok=True)
                    code = run(argv, emit, {"GIT_TERMINAL_PROMPT": "0"})
                    emit("Pronto. Nada foi compilado nem executado." if code == 0 else "Falha no clone.")
                    return code
                return self._json({"job": jm.start("Clonando " + name, do_clone).id})
            if segs == ["api", "job", "release"]:
                name, asset = str(body.get("full_name", "")), str(body.get("asset", ""))
                try:
                    rel = github.latest_release(name, gh_fetch)
                except github.GithubError as exc:
                    return self._json({"error": str(exc)}, 502)
                found = next((a for a in (rel or {}).get("assets", []) if a["name"] == asset), None)
                if not found:
                    return self._json({"error": "arquivo nao encontrado na release"}, 400)
                dest = home_dir / "Downloads" / "Nightmare" / name.replace("/", "__") / github.safe_filename(asset)

                def do_dl(emit):
                    emit(f"Baixando {asset} ({found['size'] // 1024} KiB) de {rel['tag']}...")
                    n, sha = fetchmod.download(found["url"], dest, github.MAX_ASSET_BYTES, open_url)
                    emit(f"Salvo em {dest}\nSHA256 {sha}\nNada foi executado. Confira o hash com o publicado pelo projeto.")
                    return 0
                return self._json({"job": jm.start("Baixando " + asset, do_dl).id})
            if segs == ["api", "job", "kali"]:
                name = str(body.get("name", ""))
                if not kali.NAME_RE.match(name):
                    return self._json({"error": "nome invalido"}, 400)
                if access.locked(["kali"]):
                    return self._json({"error": access.REASON}, 403)
                return self._json({"job": jm.start("Kali: " + name, lambda emit: kali.install(name, home_dir, kali_fetch or _kali_fetch, emit)).id})
            if segs == ["api", "clone"]:
                name = str(body.get("full_name", ""))
                if not github.valid_full_name(name):
                    return self._json({"error": "repositorio invalido"}, 400)
                ok = launch(["nightmare-store", "github", "clone", name])
                return self._json({"opened": ok})
            return self._send(404, b"not found", "text/plain")

    return ThreadingHTTPServer(("127.0.0.1", port), Handler), tok


MENU = [("Ferramentas", "nav [data-v=tools]"), ("Coleções", "nav [data-v=collections]"), ("GitHub", "nav [data-v=github]"),
        ("Sobre o catálogo", "nav [data-v=about]"), ("Plano de instalação", "#planbtn")]


def serve(cat: Catalog, arsenal: bool = False) -> int:
    """Opens the store (or the password-protected Arsenal) as a desktop window."""
    from nightmare_app.window import open_app

    srv, tok = make_server(cat, arsenal=arsenal)
    title = "Nightmare Arsenal" if arsenal else "Loja Nightmare"
    return open_app(srv, tok, title, MENU, "security-high" if arsenal else "system-software-install")


LOCK_PAGE = (Path(__file__).with_name("lock.html").read_text(encoding="utf-8") if Path(__file__).with_name("lock.html").exists() else "")
PAGE = (open(os.path.join(os.path.dirname(__file__), "page.html"), encoding="utf-8").read()
        if os.path.exists(os.path.join(os.path.dirname(__file__), "page.html")) else "")
if not PAGE:  # pragma: no cover
    print("page.html missing", file=sys.stderr)
