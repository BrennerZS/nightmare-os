from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import STATUS
from .core import Audit, Executor, NullProvider, Memory, ToolError, default_registry, offline_intent

STATE = Path(os.environ.get("NIGHTMARE_AI_STATE", "/var/lib/nightmare/ai"))


def _confirm(msg: str) -> bool:
    print(f"Confirm: {msg}\nType 'yes' to proceed: ", end="", flush=True)
    return sys.stdin.readline().strip() == "yes"


def main(argv=None, roles=None) -> int:
    p = argparse.ArgumentParser(prog="nightmare-ai", description=STATUS)
    p.add_argument("--state", type=Path, default=STATE)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("tools"); x = s.add_parser("ask"); x.add_argument("text")
    x = s.add_parser("run"); x.add_argument("tool"); x.add_argument("params", nargs="*", help="key=value")
    x = s.add_parser("know", help="pergunta ao Night (busca offline na documentação)"); x.add_argument("text", nargs="+")
    x = s.add_parser("learn", help="ensina uma nota ao Night"); x.add_argument("text")
    x = s.add_parser("notes", help="lista ou apaga notas ensinadas"); x.add_argument("action", choices=["list", "forget"], nargs="?", default="list"); x.add_argument("n", nargs="?", type=int)
    x = s.add_parser("gui", help="janela de conversa (somente 127.0.0.1)"); x.add_argument("--no-open", action="store_true"); x.add_argument("--port", type=int, default=0)
    s.add_parser("audit-verify"); m = s.add_parser("memory"); m.add_argument("action", choices=["add", "list", "forget"]); m.add_argument("arg", nargs="?")
    a = p.parse_args(argv)
    if a.cmd in ("know", "learn", "notes", "gui"):
        return _night(a)
    reg, audit = default_registry(), Audit(a.state / "audit.jsonl")
    if roles is None:
        roles = {"owner"} if os.geteuid() == 0 else {"user"}
    ex = Executor(reg, audit, roles, _confirm)
    try:
        if a.cmd == "tools":
            for t in reg.tools.values():
                print(f"{t.name:20} {t.risk:10} {t.description}")
        elif a.cmd == "ask":
            tool = offline_intent(a.text)
            print(ex.execute(tool) if tool else NullProvider().complete([{"role": "user", "content": a.text}]))
        elif a.cmd == "run":
            print(ex.execute(a.tool, dict(kv.split("=", 1) for kv in a.params)))
        elif a.cmd == "audit-verify":
            ok = audit.verify(); print("audit chain ok" if ok else "audit chain BROKEN"); return 0 if ok else 1
        else:
            mem = Memory(a.state / "memory.json")
            if a.action == "add": print(mem.add(a.arg or ""))
            elif a.action == "forget": mem.forget(int(a.arg)); print("forgotten")
            else: print("\n".join(f"{i}. {t}" for i, t in enumerate(mem.list(), 1)) or "memory is empty")
    except (ToolError, ValueError, IndexError) as e:
        print(f"error: {e}", file=sys.stderr); return 2
    return 0


def _night(a) -> int:
    from . import knowledge as kn
    notes = kn.Notes(a.state / "notes.jsonl")
    try:
        if a.cmd == "gui":
            from .webui import serve
            return serve(a.state, a.port, not a.no_open)
        if a.cmd == "learn":
            print(f"anotado ({notes.add(a.text)} nota(s))")
        elif a.cmd == "notes":
            if a.action == "forget":
                notes.forget(a.n or 0); print("esquecida")
            else:
                print("\n".join(f"{i}. {t}" for i, t in enumerate(notes.list(), 1)) or "nenhuma nota")
        else:
            r = kn.answer(" ".join(a.text), kn.Index(kn.load_base() + notes.chunks()), kn.llm_from_env())
            print(r["answer"])
            for c in r["commands"]:
                print(f"  $ {c}")
            if r["sources"]:
                print("Fontes: " + ", ".join(dict.fromkeys(x["source"] for x in r["sources"])))
            print(f"(confiança: {r['confidence']})")
    except (ValueError, IndexError) as e:
        print(f"error: {e}", file=sys.stderr); return 2
    return 0
