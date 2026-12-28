"""nightmare-store command line."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .catalog import DEFAULT_DIR, Catalog
from .plan import make_plan, run_plan


def _line(e) -> str:
    flag = "" if e.installable else f"  [{e.status}]"
    return f"{e.name:<28} {e.version:<14} {', '.join(e.categories)[:40]:<40} {e.desc[:60]}{flag}"


def _github(a) -> int:
    import os
    import subprocess

    from . import github
    try:
        if a.action == "search":
            for r in github.search(a.arg):
                print(f"{r['full_name']:<44} {r['stars']:>7}*  {r['language']:<12} {r['description'][:70]}")
            return 0
        dest = os.path.join(os.path.expanduser("~"), "Projetos", "github")
        cmd = github.clone_command(a.arg, dest)
    except github.GithubError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    print("AVISO:", github.NOTICE)
    print("Destino:", cmd[-1])
    ok = a.yes
    if not ok:
        try:
            ok = input("Digite CLONAR para continuar: ").strip() == "CLONAR"
        except EOFError:
            ok = False
    if not ok:
        print("Cancelado. Nada foi baixado.")
        return 0
    os.makedirs(dest, exist_ok=True)
    return subprocess.run(cmd, check=False).returncode  # noqa: S603


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="nightmare-store", description="Loja e Security Arsenal do Nightmare OS")
    ap.add_argument("--catalog", default=str(DEFAULT_DIR), help="pasta com blackarch.json e kali.json")
    ap.add_argument("--json", action="store_true", help="saida em JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="busca por nome ou descricao")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("--category", default="")
    s.add_argument("--status", default="", choices=["", "ok", "python2-eol", "broken", "kali-only"])
    s.add_argument("--source", default="", choices=["", "blackarch", "arch-official", "kali"])
    s.add_argument("--limit", type=int, default=50)
    i = sub.add_parser("info", help="detalhes de uma ferramenta")
    i.add_argument("name")
    sub.add_parser("categories", help="categorias e contagens")
    sub.add_parser("collections", help="colecoes (grupos do BlackArch)")
    sub.add_parser("stats", help="totais e proveniencia do catalogo")
    p = sub.add_parser("plan", help="mostra o que seria instalado (nao instala)")
    p.add_argument("names", nargs="*")
    p.add_argument("--collection", default="")
    n = sub.add_parser("install", help="instala com confirmacao")
    n.add_argument("names", nargs="*")
    n.add_argument("--collection", default="")
    n.add_argument("--yes", action="store_true", help="confirma sem perguntar (use com cuidado)")
    n.add_argument("--allow-large", action="store_true")
    n.add_argument("--refresh", action="store_true", help="prepara chaveiro e sincroniza bancos (pacman -Sy) antes")
    k = sub.add_parser("kali-install", help="EXPERIMENTAL: extrai um pacote do Kali em ~/.local/opt (sem apt, sem root)")
    k.add_argument("name")
    sub.add_parser("gui", help="abre a loja em janela propria")
    sub.add_parser("arsenal", help="abre o Arsenal (ferramentas de seguranca, com senha)")
    sub.add_parser("access", help="situacao do acesso as ferramentas de seguranca e como pedir")
    u = sub.add_parser("unlock", help="ativa o codigo recebido do dono (use sudo)")
    u.add_argument("code", help="codigo do dono; - le da entrada padrao")
    gh = sub.add_parser("github", help="busca e clona repositorios publicos do GitHub")
    gh.add_argument("action", choices=["search", "clone"])
    gh.add_argument("arg", help="texto da busca ou dono/repositorio")
    gh.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd in ("access", "unlock"):
        from . import access
        if a.cmd == "unlock":
            try:
                code = sys.stdin.readline().rstrip("\n") if a.code == "-" else a.code
                print(f"liberado para {access.unlock(code)}")
                return 0
            except (ValueError, OSError) as exc:
                print(f"nao liberado: {exc}", file=sys.stderr)
                return 1
        nid = access.my_id()
        if not access.locked(["blackarch"]):
            print("ferramentas de seguranca: liberadas")
            return 0
        print(f"ferramentas de seguranca: sob solicitacao\nseu Nightmare ID: {nid or '(nao encontrado)'}")
        print(access.whatsapp_url(access.config(), nid) or "numero de WhatsApp ainda nao configurado nesta imagem")
        print("Com o codigo em maos: sudo nightmare-store unlock CODIGO")
        return 0
    if a.cmd == "github":
        return _github(a)
    try:
        cat = Catalog.load(a.catalog)
    except (OSError, ValueError, KeyError) as exc:
        print(f"nao foi possivel ler o catalogo em {a.catalog}: {exc}", file=sys.stderr)
        return 1

    if a.cmd == "kali-install":
        from pathlib import Path

        from . import access, kali
        if access.locked(["kali"]):
            print(f"erro: {access.REASON}", file=sys.stderr)
            return 1
        from .fetch import DownloadError, download
        import tempfile

        def fetch(url: str, cap: int) -> bytes:
            with tempfile.TemporaryDirectory() as d:
                download(url, Path(d) / "f", cap)
                return (Path(d) / "f").read_bytes()
        try:
            return kali.install(a.name, Path.home(), fetch, print)
        except (kali.KaliError, DownloadError) as exc:
            print(f"erro: {exc}", file=sys.stderr)
            return 1
    if a.cmd == "gui":
        from .webui import serve
        return serve(cat)
    if a.cmd == "arsenal":
        from .webui import serve
        return serve(cat, arsenal=True)
    if a.cmd == "search":
        rows = cat.search(a.query, a.category, a.status, a.source, a.limit)
        if a.json:
            print(json.dumps([e.to_dict() for e in rows], ensure_ascii=False))
        else:
            for e in rows:
                print(_line(e))
            print(f"-- {len(rows)} resultado(s)")
        return 0
    if a.cmd == "info":
        e = cat.by_name.get(a.name)
        if e is None:
            print(f"{a.name}: nao consta no catalogo. Parecidos: {', '.join(cat.similar(a.name)) or 'nenhum'}")
            return 1
        print(json.dumps(e.to_dict(), ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "categories":
        for k, v in cat.categories().items():
            print(f"{v:>5}  {k}")
        return 0
    if a.cmd == "collections":
        for k, v in cat.collections().items():
            print(f"{len(v):>5}  {k}")
        return 0
    if a.cmd == "stats":
        by: dict[str, int] = {}
        for e in cat.entries:
            by[e.status] = by.get(e.status, 0) + 1
        print(json.dumps({"total": len(cat.entries), "por_status": by, "proveniencia": cat.meta}, ensure_ascii=False, indent=2))
        return 0

    names = list(a.names)
    if a.collection:
        col = cat.collections().get(a.collection)
        if col is None:
            print(f"colecao desconhecida: {a.collection}. Veja: nightmare-store collections", file=sys.stderr)
            return 1
        names += col
    if not names:
        print("informe pacotes ou --collection", file=sys.stderr)
        return 1
    plan = make_plan(cat, names)
    print(f"Instalar ({len(plan.install)}): {' '.join(plan.install[:40])}{' ...' if len(plan.install) > 40 else ''}")
    for name, why in plan.skipped[:40]:
        print(f"Ignorado: {name} - {why}")
    for note in plan.notices:
        print(f"AVISO: {note}")
    if a.cmd == "plan":
        print("Comando que seria executado:", " ".join(plan.command()[:6]), "...")
        return 0
    if not plan.install:
        return 2
    confirmed = a.yes
    if not confirmed:
        try:
            confirmed = input("Digite INSTALAR para continuar: ").strip() == "INSTALAR"
        except EOFError:
            confirmed = False
    if not confirmed:
        print("Cancelado. Nada foi alterado.")
        return 0
    return run_plan(plan, True, a.allow_large, refresh=a.refresh, noconfirm=a.yes)


if __name__ == "__main__":
    raise SystemExit(main())
