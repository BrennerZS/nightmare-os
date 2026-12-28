"""Runs a ``BaseHTTPRequestHandler`` in memory: same routes and checks as the HTTP server, without a socket."""

from __future__ import annotations

from io import BytesIO


def handle(handler_cls, method: str, target: str, headers: dict[str, str] | None = None, body: bytes = b"") -> tuple[int, dict[str, str], bytes]:
    hdr = {k: v for k, v in (headers or {}).items() if k.lower() not in ("host", "origin", "content-length")}
    hdr["Host"] = "127.0.0.1"  # the only caller is our own window
    if method not in ("GET", "HEAD"):
        hdr["Content-Length"] = str(len(body))
    if any(c in s for c in "\r\n" for s in (method, target, *hdr, *hdr.values())):
        return 400, {}, b"bad request"
    raw = f"{method} {target} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in hdr.items()) + "\r\n"

    class Memory(handler_cls):
        def __init__(self):  # no socket, so BaseHTTPRequestHandler.__init__ is not called
            self.rfile, self.wfile = BytesIO(raw.encode("latin-1") + body), BytesIO()
            self.client_address, self.server, self.close_connection = ("127.0.0.1", 0), None, True
            self.handle_one_request()

    out = Memory().wfile.getvalue()
    head, _, payload = out.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split()[1]) if lines and len(lines[0].split()) > 1 else 500
    return status, dict(ln.split(": ", 1) for ln in lines[1:] if ": " in ln), payload
