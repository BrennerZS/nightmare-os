"""Identity Console data layer: the platform's OWN registered users, never a people-search engine.

CPF is accepted only with a recorded legal basis, shown masked, revealed only to roles holding
identity.reveal for a stated purpose, never written to the audit log, and never present in exports.
A valid CPF is only a format and check-digit match, not proof of identity."""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from collections.abc import Callable
from pathlib import Path

from . import rbac
from .audit import AuditLog

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
LEGAL_BASES = ("consent", "contract", "legal-obligation", "legitimate-interest")


class DirectoryError(Exception):
    pass


def validate_cpf(value: str) -> str:
    """Return the 11 digits or raise. Checks length and the two check digits only."""
    digits = re.sub(r"[.\-\s]", "", value)
    if not re.fullmatch(r"\d{11}", digits) or len(set(digits)) == 1:
        raise DirectoryError("invalid CPF")
    for n in (9, 10):
        total = sum(int(d) * w for d, w in zip(digits[:n], range(n + 1, 1, -1)))
        check = (total * 10 % 11) % 10
        if check != int(digits[n]):
            raise DirectoryError("invalid CPF")
    return digits


def mask_cpf(digits: str) -> str:
    return f"***.***.***-{digits[-2:]}"


class Directory:
    def __init__(self, path: Path, audit: AuditLog, clock: Callable[[], float] = time.time):
        self.path, self.audit, self.clock = path, audit, clock

    def _load(self) -> dict:
        return json.loads(self.path.read_text()) if self.path.is_file() else {}

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh)
        os.replace(tmp, self.path)

    def _need(self, role: rbac.Role | None, perm: str, actor: str, action: str) -> None:
        if not rbac.allowed(role, perm):
            self.audit.append(actor, action, None, "denied", {"needs": perm})
            raise DirectoryError(f"permission {perm} required")

    def _event(self, rec: dict, what: str, actor: str) -> None:
        rec["history"].append({"t": int(self.clock()), "event": what, "by": actor})

    def add(self, actor: str, role: rbac.Role | None, email: str, *, cpf: str | None = None, legal_basis: str | None = None, purpose: str | None = None) -> str:
        self._need(role, "identity.manage", actor, "directory.add")
        if not EMAIL_RE.match(email):
            raise DirectoryError("invalid email")
        data = self._load()
        if any(r["email"] == email.lower() for r in data.values()):
            raise DirectoryError("email already registered")
        digits = None
        if cpf:
            digits = validate_cpf(cpf)
            if legal_basis not in LEGAL_BASES or not purpose:
                raise DirectoryError("CPF needs a legal basis and a purpose (data minimization)")
        uid = "u-" + secrets.token_hex(6)
        rec = {"id": uid, "email": email.lower(), "email_verified": False, "cpf": digits, "legal_basis": legal_basis if digits else None, "purpose": purpose if digits else None, "mfa": False, "roles": [], "suspended": False, "history": []}
        self._event(rec, "created", actor)
        data[uid] = rec
        self._save(data)
        self.audit.append(actor, "directory.add", uid, "ok", {"cpf_stored": bool(digits)})
        return uid

    def view(self, rec: dict) -> dict:
        out = {k: rec[k] for k in ("id", "email", "email_verified", "mfa", "roles", "suspended")}
        out["cpf"] = mask_cpf(rec["cpf"]) if rec["cpf"] else None
        return out

    def find(self, actor: str, role: rbac.Role | None, by: str, value: str, purpose: str = "") -> dict | None:
        if by not in ("id", "email", "cpf"):
            raise DirectoryError("search by id, email or cpf only")
        self._need(role, "identity.reveal" if by == "cpf" else "identity.list", actor, "directory.find")
        if by == "cpf":
            if not purpose.strip():
                raise DirectoryError("searching by CPF needs a stated purpose")
            value = validate_cpf(value)
        data = self._load()
        key = {"id": "id", "email": "email", "cpf": "cpf"}[by]
        hit = next((r for r in data.values() if r[key] == (value.lower() if by == "email" else value)), None)
        self.audit.append(actor, "directory.find", hit["id"] if hit else None, "ok" if hit else "not-found", {"by": by, **({"purpose": purpose} if by == "cpf" else {})})
        return self.view(hit) if hit else None

    def reveal_cpf(self, actor: str, role: rbac.Role | None, uid: str, purpose: str) -> str:
        self._need(role, "identity.reveal", actor, "directory.reveal")
        if not purpose.strip():
            raise DirectoryError("revealing needs a stated purpose")
        rec = self._load().get(uid)
        if not rec or not rec["cpf"]:
            raise DirectoryError("no CPF on record")
        self.audit.append(actor, "directory.reveal", uid, "ok", {"purpose": purpose})
        return rec["cpf"]

    def set_suspended(self, actor: str, role: rbac.Role | None, uid: str, suspended: bool, reason: str) -> None:
        self._need(role, "identity.manage", actor, "directory.suspend")
        data = self._load()
        if uid not in data:
            raise DirectoryError("unknown user")
        data[uid]["suspended"] = suspended
        self._event(data[uid], ("suspended: " if suspended else "recovered: ") + reason, actor)
        self._save(data)
        self.audit.append(actor, "directory.suspend" if suspended else "directory.recover", uid, "ok", {"reason": reason})

    def export(self, actor: str, role: rbac.Role | None) -> list[dict]:
        """Administration export: masked CPF only, no history, no raw CPF under any role."""
        self._need(role, "audit.export", actor, "directory.export")
        rows = [self.view(r) for r in self._load().values()]
        self.audit.append(actor, "directory.export", None, "ok", {"rows": len(rows)})
        return rows

    def apply_retention(self, actor: str, role: rbac.Role | None, days: int) -> int:
        self._need(role, "identity.manage", actor, "directory.retention")
        cutoff = self.clock() - days * 86400
        data, removed = self._load(), 0
        for rec in data.values():
            keep = [h for h in rec["history"] if h["t"] >= cutoff]
            removed += len(rec["history"]) - len(keep)
            rec["history"] = keep
        self._save(data)
        self.audit.append(actor, "directory.retention", None, "ok", {"removed": removed, "days": days})
        return removed
