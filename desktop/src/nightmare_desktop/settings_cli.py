"""nightmare-settings: read pages, open the local web view, change a few safe settings."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

from . import settings, webui


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="nightmare-settings", description="Central de Configuracoes do Nightmare OS")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pages", help="lista as paginas")
    sh = sub.add_parser("show", help="mostra o estado real de uma pagina")
    sh.add_argument("page", choices=settings.PAGES)
    sv = sub.add_parser("serve", help="abre a Central no navegador (somente 127.0.0.1)")
    sv.add_argument("--no-open", action="store_true")
    sv.add_argument("--port", type=int, default=0)
    ap = sub.add_parser("set", help="altera fuso horario, hostname ou teclado do console")
    ap.add_argument("kind", choices=["timezone", "hostname", "keymap"])
    ap.add_argument("value")
    ap.add_argument("--yes", action="store_true")
    a = p.parse_args(argv)
    if a.cmd == "pages":
        print("\n".join(settings.PAGES))
        return 0
    if a.cmd == "show":
        print(json.dumps(settings.read_page(a.page), ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "serve":
        srv, tok = webui.make_server(port=a.port)
        url = f"http://127.0.0.1:{srv.server_address[1]}/{tok}/"
        print(f"Central de Configuracoes em {url}\nCtrl+C encerra. Acessivel apenas neste computador.")
        if not a.no_open:
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603,S607
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    confirmed = a.yes
    if not confirmed:
        try:
            confirmed = input(f"Alterar {a.kind} para {a.value!r}? Digite SIM: ").strip() == "SIM"
        except EOFError:
            confirmed = False
    if not confirmed:
        print("Cancelado. Nada foi alterado.")
        return 0
    code = settings.apply_change(a.kind, a.value, True)
    if code == 2:
        print("Valor recusado (formato invalido ou fuso inexistente).", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
