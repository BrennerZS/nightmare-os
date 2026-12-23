"""Catalogue built ONLY from the repositories pacman is configured with. No bundled entries."""

from __future__ import annotations

import re

from .common import Runner, default_runner

NAME = re.compile(r"^[a-z0-9@._+-]+$")


def catalogue(run: Runner = default_runner) -> list[dict]:
    r = run(["pacman", "-Sl"])
    items = []
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            items.append({"repo": parts[0], "name": parts[1], "version": parts[2], "installed": "[installed" in line})
    return items


def search(query: str, run: Runner = default_runner) -> list[dict]:
    q = query.lower()
    return [i for i in catalogue(run) if q in i["name"].lower()]


def info(name: str, run: Runner = default_runner) -> dict | None:
    if not NAME.match(name):
        raise ValueError(f"invalid package name: {name!r}")
    r = run(["pacman", "-Si", "--", name])
    if r.returncode != 0:
        return None
    fields = {}
    for line in r.stdout.splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip()
    return fields


def empty_state(items: list[dict]) -> str | None:
    return None if items else "catalogue is empty: no repository data available (run 'pacman -Sy' with network access)"
