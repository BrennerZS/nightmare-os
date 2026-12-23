"""Authorization scope. An assessment target must be listed explicitly; everything else is refused."""

from __future__ import annotations

import ipaddress
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path


class ScopeError(ValueError):
    pass


@dataclass(frozen=True)
class Scope:
    name: str
    authorized_by: str
    reference: str  # contract, ticket or written authorization identifier
    valid_until: date
    networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]

    @classmethod
    def load(cls, path: Path) -> "Scope":
        d = json.loads(path.read_text())
        for k in ("name", "authorized_by", "reference", "valid_until", "networks"):
            if not d.get(k):
                raise ScopeError(f"scope file lacks {k}: no authorization record, no testing")
        nets = tuple(ipaddress.ip_network(n, strict=True) for n in d["networks"])
        for n in nets:
            if n.prefixlen == 0 or (n.version == 4 and n.prefixlen < 16) or (n.version == 6 and n.prefixlen < 48):
                raise ScopeError(f"network {n} is too broad for a single authorization")
        return cls(d["name"], d["authorized_by"], d["reference"], date.fromisoformat(d["valid_until"]), nets)

    def check(self, target: str, today: date) -> None:
        if today > self.valid_until:
            raise ScopeError(f"authorization {self.reference} expired on {self.valid_until}")
        try:
            ip = ipaddress.ip_address(target)
        except ValueError:
            raise ScopeError("targets must be IP addresses listed in scope (names are not resolved)") from None
        if not any(ip in n for n in self.networks):
            raise ScopeError(f"{target} is outside the authorized scope")
