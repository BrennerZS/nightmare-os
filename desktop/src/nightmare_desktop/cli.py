"""nightmare-apps: list, search and launch applications; run a fixed session action."""

from __future__ import annotations

import argparse
import sys

from . import apps, session


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="nightmare-apps")
    sub = p.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list", help="print every visible application as JSON")
    ls.add_argument("query", nargs="?", default="", help="optional search text")
    la = sub.add_parser("launch", help="start an application by desktop-entry id")
    la.add_argument("app_id")
    se = sub.add_parser("session", help="run a fixed session action")
    se.add_argument("action", choices=sorted(session.ACTIONS))
    sub.add_parser("whoami", help="print the login name and, if present, the Nightmare ID as JSON")
    args = p.parse_args(argv)
    if args.cmd == "list":
        print(apps.to_json(apps.search(apps.load_apps(), args.query)))
        return 0
    if args.cmd == "whoami":
        print(apps.whoami_json())
        return 0
    if args.cmd == "launch":
        return apps.launch(args.app_id)
    return session.run(args.action)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
