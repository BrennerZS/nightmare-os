"""Owner Console, visual overview. Read-only, except creating the first owner account of a machine.

The page shows accounts, Nightmare IDs, roles, MFA and the audit chain. It has no button that changes anything:
changes stay in the terminal (`sudo nightmare-owner ...`), where MFA and the typed confirmation happen.
Access control is the real one: the command only starts after `authorize()` (role + MFA when the policy asks) passed in
the terminal, the server listens on 127.0.0.1 only, and every URL carries a random token.
There is no password in this page and no password gate in JavaScript: a client-side gate would only look like security.
"""

from __future__ import annotations

import json
import secrets
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .audit import AuditLog
from .ids import IdRegistry

RECENT = 25


def overview(ctx) -> dict:
    from .cli import MFA_NAME_RE, mfa_path  # late import: cli imports this module

    users = []
    reg = IdRegistry(ctx.paths)
    for u in ctx.accounts.list_users():
        mfa = bool(MFA_NAME_RE.match(u.name) and mfa_path(ctx.paths, u.name).is_file())
        users.append({"name": u.name, "uid": u.uid, "role": u.role or "-", "locked": u.locked, "password_changed": u.password_changed,
                      "mfa": mfa, "id": reg.ensure(u.name)})
    anchor = AuditLog.read_anchor(ctx.paths.audit_anchor)
    res = ctx.audit.verify(expected_head=anchor)
    recent = [{k: r.get(k) for k in ("seq", "ts", "actor", "action", "target", "outcome")} for r in ctx.audit.read()[-RECENT:]][::-1]
    return {"users": users, "audit": {"ok": res.ok, "count": res.count, "reason": "" if res.ok else str(res.reason), "anchored": anchor is not None},
            "recent": recent, "viewer": ctx.actor, "role": ctx.actor_role.name if ctx.actor_role else "none",
            "mfa_required_for": sorted(ctx.policy.mfa.required_for)}


def pkexec_owner(args: list[str], stdin: str = "") -> dict:
    """Runs one ``nightmare-owner`` command as root (the system asks for the administrator password) and reads its JSON."""
    try:
        proc = subprocess.run(["pkexec", "/usr/bin/nightmare-owner", *args], input=stdin, capture_output=True, text=True, timeout=180, check=False)  # noqa: S603,S607
        return json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"error": "Não foi possível obter autorização de administrador."}


def make_server(ctx=None, port: int = 0, token: str | None = None, admin=None) -> tuple[ThreadingHTTPServer, str]:
    """With ``ctx`` the data is read directly (already authorized). With ``admin`` (app mode) each request goes
    through ``admin(args, stdin)``, and the only write is creating the first owner account of this machine."""
    read = (lambda: overview(ctx)) if admin is None else (lambda: admin(["overview"], ""))
    tok = token or secrets.token_urlsafe(24)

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

        def do_GET(self):  # noqa: N802
            host = (self.headers.get("Host") or "").split(":")[0]
            segs = urlsplit(self.path).path.strip("/").split("/")
            if host not in ("127.0.0.1", "localhost") or not segs or not secrets.compare_digest(segs[0], tok):
                return self._send(404, b"not found", "text/plain")
            rest = segs[1:]
            if not rest:
                page = PAGE if admin is None else PAGE.replace("<!--claim-->", CLAIM_FORM)  # the form only exists in app mode
                return self._send(200, page.encode(), "text/html; charset=utf-8")
            if rest == ["api", "overview"]:
                return self._send(200, json.dumps(read(), ensure_ascii=False).encode(), "application/json")
            return self._send(404, b"not found", "text/plain")

        def do_POST(self):  # noqa: N802
            segs = urlsplit(self.path).path.strip("/").split("/")
            if admin is None:
                return self._send(405, b"read-only", "text/plain")
            if self.headers.get("X-Nightmare") != "1" or len(segs) != 3 or segs[1:] != ["api", "claim"] or not secrets.compare_digest(segs[0], tok):
                return self._send(404, b"not found", "text/plain")
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(min(max(n, 0), 2000)).decode("utf-8", "replace")
            return self._send(200, json.dumps(admin(["claim"], body), ensure_ascii=False).encode(), "application/json")

        do_PUT = do_DELETE = do_PATCH = lambda self: self._send(405, b"read-only", "text/plain")  # noqa: E731

    return ThreadingHTTPServer(("127.0.0.1", port), H), tok


PAGE = (Path(__file__).with_name("console.html").read_text(encoding="utf-8") if Path(__file__).with_name("console.html").exists() else "")
CLAIM_FORM = (Path(__file__).with_name("claim.html").read_text(encoding="utf-8") if Path(__file__).with_name("claim.html").exists() else "")
