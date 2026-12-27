"""Chat window of Night (local web view). Loopback only, one random token per start. It answers; it never executes."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import knowledge as kn

MAX_BODY = 4000


def make_server(state: Path, port: int = 0, token: str | None = None, base: list[dict] | None = None, llm=None) -> tuple[ThreadingHTTPServer, str]:
    tok = token or secrets.token_urlsafe(24)
    notes = kn.Notes(state / "notes.jsonl")
    base_chunks = base if base is not None else kn.load_base()

    def index() -> kn.Index:
        return kn.Index(base_chunks + notes.chunks())

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            return

        def _send(self, code, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json")

        def _segs(self):
            host = (self.headers.get("Host") or "").split(":")[0]
            segs = urlsplit(self.path).path.strip("/").split("/")
            if host not in ("127.0.0.1", "localhost") or not segs or not secrets.compare_digest(segs[0], tok):
                return None
            return segs[1:]

        def do_GET(self):  # noqa: N802
            s = self._segs()
            if s is None:
                return self._send(404, b"not found", "text/plain")
            if not s:
                return self._send(200, PAGE.encode(), "text/html; charset=utf-8")
            if s == ["api", "notes"]:
                return self._json({"notes": notes.list(), "kb": len(base_chunks)})
            return self._send(404, b"not found", "text/plain")

        def do_POST(self):  # noqa: N802
            s = self._segs()
            if s is None or self.headers.get("X-Nightmare") != "1":
                return self._send(404, b"not found", "text/plain")
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).hostname not in ("127.0.0.1", "localhost"):
                return self._send(403, b"forbidden", "text/plain")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}") if 0 < n <= MAX_BODY else {}
            except ValueError:
                return self._json({"error": "json invalido"}, 400)
            if s == ["api", "ask"]:
                q = str(body.get("q", ""))[:500].strip()
                if not q:
                    return self._json({"error": "pergunta vazia"}, 400)
                return self._json(kn.answer(q, index(), llm))
            if s == ["api", "learn"]:
                try:
                    return self._json({"count": notes.add(str(body.get("text", "")))})
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
            if s == ["api", "forget"]:
                try:
                    notes.forget(int(body.get("n", 0)))
                    return self._json({"ok": True})
                except (IndexError, ValueError, TypeError):
                    return self._json({"error": "nota inexistente"}, 400)
            return self._send(404, b"not found", "text/plain")

    return ThreadingHTTPServer(("127.0.0.1", port), H), tok


def serve(state: Path, port: int = 0, open_browser: bool = True) -> int:
    srv, tok = make_server(state, port, llm=kn.llm_from_env())
    url = f"http://127.0.0.1:{srv.server_address[1]}/{tok}/"
    print(f"Night em {url}\nCtrl+C encerra. Acessível apenas neste computador.")
    if open_browser and shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


PAGE = (Path(__file__).with_name("page.html").read_text(encoding="utf-8") if Path(__file__).with_name("page.html").exists() else "")
