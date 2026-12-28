"""nightmare-settings: read pages, open the local web view, change a few safe settings."""

from __future__ import annotations

import argparse
import json
import sys

from . import settings, webui


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="nightmare-settings", description="Central de Configuracoes do Nightmare OS")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pages", help="lista as paginas")
    sh = sub.add_parser("show", help="mostra o estado real de uma pagina")
    sh.add_argument("page", choices=settings.PAGES)
    sub.add_parser("gui", help="abre a Central em janela propria")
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
    if a.cmd == "gui":
        from nightmare_app.window import open_app

        srv, tok = webui.make_server()
        menu = [(webui.TITLES[name], f"nav a[data-p={name}]") for name in settings.PAGES]
        return open_app(srv, tok, "Configurações do Nightmare", menu, "preferences-system")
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
