"""Local, read-only web view of the Settings Center. Loopback only, one random token per start."""

from __future__ import annotations

import html
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import settings

TITLES = {"system": "Sistema", "devices": "Bluetooth e dispositivos", "network": "Rede e Internet", "personalization": "Personalizacao",
          "apps": "Aplicativos", "accounts": "Contas", "security": "Privacidade e seguranca", "storage": "Armazenamento",
          "power": "Energia", "accessibility": "Acessibilidade", "datetime": "Data e hora", "language": "Idioma e regiao", "updates": "Atualizacoes"}

PAGE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Configuracoes - Nightmare OS</title>
<style>:root{--bg:#050505;--s:#101010;--fg:#F5F5F5;--mute:#A6A6A6;--red:#E32636;--org:#FF781F}
@media(prefers-color-scheme:light){:root{--bg:#F5F5F5;--s:#fff;--fg:#050505;--mute:#444}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;display:grid;grid-template-columns:260px 1fr;min-height:100vh}
nav{background:var(--s);border-right:1px solid #2a2a2a;padding:16px 8px}nav h1{font-size:14px;letter-spacing:.14em;margin:4px 12px 16px;color:var(--red)}
nav a{display:block;padding:10px 12px;color:var(--fg);text-decoration:none;min-height:44px}nav a[aria-current=page]{border-left:3px solid var(--red);background:#1a1a1a;color:#F5F5F5}
nav a:focus-visible{outline:2px solid var(--org)}main{padding:24px;max-width:960px}h2{margin-top:0}dl{display:grid;grid-template-columns:minmax(160px,max-content) 1fr;gap:8px 24px}
dt{color:var(--mute)}dd{margin:0;word-break:break-word}pre{margin:0;white-space:pre-wrap}
@media(max-width:700px){body{grid-template-columns:1fr}nav{border-right:0;border-bottom:1px solid #2a2a2a;display:flex;overflow-x:auto}nav h1{display:none}}</style>
<nav aria-label="Secoes"><h1>CONFIGURACOES</h1>__LINKS__</nav><main id="m" tabindex="-1"><h2>Carregando</h2></main>
<script>
const T=location.pathname.split("/")[1];const $=s=>document.querySelector(s);
const pages=__PAGES__;function show(p){document.querySelectorAll("nav a").forEach(a=>a.toggleAttribute("aria-current",a.dataset.p===p)||a.removeAttribute("aria-current"));
document.querySelectorAll("nav a").forEach(a=>{if(a.dataset.p===p)a.setAttribute("aria-current","page")});
fetch("/"+T+"/api/"+p).then(r=>r.json()).then(d=>{const m=$("#m");m.replaceChildren();const h=document.createElement("h2");h.textContent=pages[p];m.append(h);
const dl=document.createElement("dl");for(const [k,v] of Object.entries(d)){const dt=document.createElement("dt");dt.textContent=k;const dd=document.createElement("dd");
if(typeof v==="object"){const pre=document.createElement("pre");pre.textContent=JSON.stringify(v,null,2);dd.append(pre)}else dd.textContent=String(v);dl.append(dt,dd)}m.append(dl);m.focus()}).catch(()=>{$("#m").textContent="Nao foi possivel ler esta pagina."})}
document.querySelectorAll("nav a").forEach(a=>a.addEventListener("click",e=>{e.preventDefault();show(a.dataset.p)}));show("system");
</script></html>"""


def render_index() -> str:
    links = "".join(f'<a href="#{p}" data-p="{p}">{html.escape(TITLES[p])}</a>' for p in settings.PAGES)
    return PAGE.replace("__LINKS__", links).replace("__PAGES__", json.dumps({p: TITLES[p] for p in settings.PAGES}))


def make_server(root: Path | str = "/", port: int = 0, token: str | None = None, runner=None) -> tuple[ThreadingHTTPServer, str]:
    tok = token or secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # keep the terminal quiet
            return

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            host = (self.headers.get("Host") or "").split(":")[0]
            parts = self.path.split("?")[0].strip("/").split("/")
            if host not in ("127.0.0.1", "localhost") or not parts or not secrets.compare_digest(parts[0], tok):
                return self._send(404, b"not found", "text/plain")
            if len(parts) == 1:
                return self._send(200, render_index().encode(), "text/html; charset=utf-8")
            if len(parts) == 3 and parts[1] == "api" and parts[2] in settings.PAGES:
                data = settings.read_page(parts[2], root, runner)
                return self._send(200, json.dumps(data, ensure_ascii=False).encode(), "application/json")
            return self._send(404, b"not found", "text/plain")

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return srv, tok
