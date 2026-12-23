#!/usr/bin/env python3
"""Render shell/web/console.html from the template, embedding facts taken from the code (roles, permissions,
module status, package tiers, policy floors). Sample users and audit rows are labelled as samples in the page."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "identity" / "src"))

from nightmare_identity import policy, rbac  # noqa: E402
from nightmare_identity.modules import MODULES  # noqa: E402

ON_DEMAND = {"security-heavy", "development-extended"}


def data() -> dict:
    tiers = []
    for f in sorted((ROOT / "packages" / "tiers").glob("*.txt")):
        count = sum(1 for ln in f.read_text().splitlines() if ln.split("#", 1)[0].strip())
        tiers.append({"name": f.stem, "count": count, "on_demand": f.stem in ON_DEMAND})
    pw = policy.PasswordPolicy()
    return {
        "roles": [{"name": r.name, "group": r.group, "gid": r.gid, "sudo": r.sudo, "permissions": sorted(r.permissions)} for r in rbac.ROLES],
        "permissions": list(rbac.PERMISSIONS),
        "modules": [{"name": m.name, "status": m.status, "note": m.note} for m in MODULES],
        "tiers": tiers,
        "policy": {"min_length": pw.min_length, "min_classes": pw.min_classes, "mfa_required_for": sorted(policy.SENSITIVE_BASELINE)},
        "iso_limit_gb": 5,
        "sample_users": [
            {"id": "u-sample01", "email": "exemplo1@example.invalid", "cpf": "***.***.***-00", "role": "analyst", "mfa": True, "suspended": False},
            {"id": "u-sample02", "email": "exemplo2@example.invalid", "cpf": "***.***.***-00", "role": "user", "mfa": False, "suspended": False},
            {"id": "u-sample03", "email": "exemplo3@example.invalid", "cpf": "sem CPF", "role": "auditor", "mfa": True, "suspended": True},
        ],
        "sample_audit": [
            {"seq": 1, "ts": "exemplo", "actor": "owner", "action": "users.add", "outcome": "ok", "hash": "0000…exemplo"},
            {"seq": 2, "ts": "exemplo", "actor": "owner", "action": "directory.reveal", "outcome": "ok", "hash": "0000…exemplo"},
            {"seq": 3, "ts": "exemplo", "actor": "admin", "action": "directory.reveal", "outcome": "denied", "hash": "0000…exemplo"},
        ],
    }


PAGES = ("console", "desktop")


def render(page: str = "console") -> str:
    tpl = (ROOT / "shell" / "web" / f"{page}.template.html").read_text(encoding="utf-8")
    payload = json.dumps(data(), ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    return tpl.replace("/*__DATA__*/null", payload)


if __name__ == "__main__":
    for page in PAGES:
        out = ROOT / "shell" / "web" / f"{page}.html"
        out.write_text(render(page), encoding="utf-8")
        print(f"wrote {out}")
