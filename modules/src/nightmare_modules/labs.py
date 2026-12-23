"""Isolated lab networks. The malware-analysis lab has NO route out by default: it lives in a network
namespace without a default route, with a drop-everything firewall. Commands are printed unless --apply."""

from __future__ import annotations

import re

from .common import Runner, default_runner

NAME = re.compile(r"^[a-z][a-z0-9-]{1,20}$")


def ruleset() -> str:
    return """table inet nm_lab {
    chain input {
        type filter hook input priority 0; policy drop;
        iif "lo" accept
    }
    chain forward {
        type filter hook forward priority 0; policy drop;
    }
    chain output {
        type filter hook output priority 0; policy drop;
        oif "lo" accept
    }
}
"""


def plan_up(name: str) -> list[list[str]]:
    if not NAME.match(name):
        raise ValueError("lab name must be lowercase letters, digits and '-'")
    ns = f"nm-lab-{name}"
    return [["ip", "netns", "add", ns], ["ip", "-n", ns, "link", "set", "lo", "up"], ["ip", "netns", "exec", ns, "nft", "-f", "-"]]


def check_isolation(name: str, run: Runner = default_runner) -> tuple[bool, str]:
    """True only when the namespace exists, has no default route and has only loopback interfaces up."""
    ns = f"nm-lab-{name}"
    routes = run(["ip", "-n", ns, "route", "show"])
    if routes.returncode != 0:
        return False, f"namespace {ns} not found or not readable"
    if "default" in routes.stdout:
        return False, "the lab has a default route: NOT isolated"
    links = run(["ip", "-n", ns, "-o", "link", "show"])
    other = [ln for ln in links.stdout.splitlines() if ": lo:" not in ln and ln.strip()]
    if other:
        return False, "the lab has non-loopback interfaces: NOT isolated"
    return True, "no default route, loopback only"
