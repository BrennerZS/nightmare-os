"""`nightmare-ops`: command line for the operational modules. Every subcommand reads real input only."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

from . import ai_future, forensics, gaming, gnss, government, industrial, intelligence, labs, soc, store, tools

STATE = Path("/var/lib/nightmare")
TIERS = Path("/usr/share/nightmare/tiers")


def _out(obj: object) -> None:
    print(json.dumps(obj, indent=2, sort_keys=True))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="nightmare-ops", description="Nightmare OS operational modules")
    p.add_argument("--state", type=Path, default=STATE, help="state directory (default /var/lib/nightmare)")
    p.add_argument("--tiers", type=Path, default=TIERS)
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("tools"); ts = t.add_subparsers(dest="sub", required=True)
    ts.add_parser("list")
    x = ts.add_parser("plan"); x.add_argument("tier")
    x = ts.add_parser("install"); x.add_argument("tier"); x.add_argument("--confirm", default="")

    s = sub.add_parser("store"); ss = s.add_subparsers(dest="sub", required=True)
    x = ss.add_parser("search"); x.add_argument("query")
    x = ss.add_parser("info"); x.add_argument("name")

    g = sub.add_parser("gov"); gs = g.add_subparsers(dest="sub", required=True)
    gs.add_parser("list")
    x = gs.add_parser("add"); x.add_argument("id"); x.add_argument("--publisher", required=True); x.add_argument("--url", required=True); x.add_argument("--terms", required=True); x.add_argument("--terms-url", default="")
    x = gs.add_parser("fetch"); x.add_argument("id")

    i = sub.add_parser("intel"); i_s = i.add_subparsers(dest="sub", required=True)
    x = i_s.add_parser("add"); x.add_argument("case"); x.add_argument("--kind", required=True); x.add_argument("--text", required=True); x.add_argument("--source", required=True); x.add_argument("--confidence", required=True); x.add_argument("--author", default="")
    x = i_s.add_parser("review"); x.add_argument("case"); x.add_argument("n", type=int); x.add_argument("--reviewer", default="")
    x = i_s.add_parser("export"); x.add_argument("case")
    x = i_s.add_parser("show"); x.add_argument("case")

    f = sub.add_parser("forensics"); fs = f.add_subparsers(dest="sub", required=True)
    x = fs.add_parser("acquire"); x.add_argument("case"); x.add_argument("source", type=Path); x.add_argument("--actor", default="")
    fs.add_parser("verify-log")
    x = fs.add_parser("verify-item"); x.add_argument("item")

    x = sub.add_parser("industrial"); x.add_argument("pcap", type=Path); x.add_argument("--port", type=int, default=502)
    x = sub.add_parser("gnss"); x.add_argument("nmea", type=Path)
    x = sub.add_parser("soc"); x.add_argument("auth_log", type=Path); x.add_argument("--threshold", type=int, default=5)

    l = sub.add_parser("lab"); ls = l.add_subparsers(dest="sub", required=True)
    ls.add_parser("ruleset")
    x = ls.add_parser("up"); x.add_argument("name"); x.add_argument("--apply", action="store_true")
    x = ls.add_parser("check"); x.add_argument("name")

    x = sub.add_parser("sec"); xs = x.add_subparsers(dest="sub", required=True)
    y = xs.add_parser("scope-check"); y.add_argument("scope_file", type=Path); y.add_argument("target")
    y = xs.add_parser("harden"); y.add_argument("--root", type=Path, default=Path("/"))
    x = sub.add_parser("dev"); x.add_argument("profile")

    sub.add_parser("gaming")
    sub.add_parser("ai")
    return p


def _who(given: str) -> str:
    return given or getpass.getuser()


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        if a.cmd == "tools":
            if a.sub == "list":
                _out({"tiers": tools.list_tiers(a.tiers), "on_demand": list(tools.ON_DEMAND)})
            elif a.sub == "plan":
                _out(tools.plan(a.tiers, a.tier))
            else:
                r = tools.install(a.tiers, a.tier, confirm=a.confirm)
                sys.stdout.write(r.stdout); sys.stderr.write(r.stderr)
                return r.returncode
        elif a.cmd == "store":
            if a.sub == "search":
                res = store.search(a.query)
                _out(res if res else {"results": [], "message": store.empty_state(res)})
            else:
                _out(store.info(a.name) or {"error": "not found"})
        elif a.cmd == "gov":
            reg = government.Registry(a.state / "government")
            if a.sub == "list":
                _out(reg.sources() or {"message": "no sources registered; add one with publisher and terms"})
            elif a.sub == "add":
                reg.add(a.id, publisher=a.publisher, url=a.url, terms=a.terms, terms_url=a.terms_url)
                print(f"registered {a.id}")
            else:
                print(reg.retrieve(a.id))
        elif a.cmd == "intel":
            case = intelligence.Case(a.state / "intelligence", a.case)
            if a.sub == "add":
                print(case.add(_who(a.author), a.kind, a.text, a.source, a.confidence))
            elif a.sub == "review":
                case.review(_who(a.reviewer), a.n); print("reviewed")
            elif a.sub == "export":
                sys.stdout.write(case.export())
            else:
                _out(case.data())
        elif a.cmd == "forensics":
            base = a.state / "forensics"
            if a.sub == "acquire":
                print(forensics.acquire(base, a.source, _who(a.actor), a.case))
            elif a.sub == "verify-log":
                ok, msg = forensics.Custody(base).verify(); print(msg); return 0 if ok else 1
            else:
                ok = forensics.verify_item(base, a.item); print("match" if ok else "MISMATCH or unknown item"); return 0 if ok else 1
        elif a.cmd == "industrial":
            _out(industrial.analyze(a.pcap, a.port))
        elif a.cmd == "gnss":
            _out(gnss.analyze(a.nmea))
        elif a.cmd == "soc":
            _out(soc.analyze_auth(a.auth_log, a.threshold))
        elif a.cmd == "lab":
            if a.sub == "ruleset":
                sys.stdout.write(labs.ruleset())
            elif a.sub == "up":
                steps = labs.plan_up(a.name)
                if not a.apply:
                    print("dry run (add --apply to execute):"); [print("  " + " ".join(s)) for s in steps]; return 0
                import subprocess
                for s in steps:
                    subprocess.run(s, check=True, input=labs.ruleset() if s[-1] == "-" else None, text=True)
                print("lab up; verify with: nightmare-ops lab check", a.name)
            else:
                ok, msg = labs.check_isolation(a.name); print(msg); return 0 if ok else 1
        elif a.cmd == "sec":
            from nightmare_security import hardening, scope

            if a.sub == "scope-check":
                from datetime import date

                scope.Scope.load(a.scope_file).check(a.target, date.today()); print("in scope")
            else:
                _out(hardening.check(a.root))
        elif a.cmd == "dev":
            from nightmare_dev import envcheck

            _out(envcheck.check(a.profile))
        elif a.cmd == "gaming":
            _out({"checks": gaming.report(), "note": gaming.DISCLAIMER})
        elif a.cmd == "ai":
            print(ai_future.STATUS)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, government.SourceError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
