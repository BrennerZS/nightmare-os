"""Nightmare ID: one stable, unique, never reused identifier per account.

Format NM-XXXX-XXXX-XXXX (12 Crockford base32 characters, 60 random bits). It is not derived from the UID,
the name or the CPF, so it can be shown in profiles, audit lines and (later) the Nightmare mail address
without leaking anything. A deleted account keeps its ID in `retired`, so an ID never points to a second person.
The mailbox address name@nightmare.local is only an IDENTITY today: there is no mail service yet.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from pathlib import Path

from .paths import Paths

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
ID_RE = re.compile(r"^NM-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")
MAIL_DOMAIN = "nightmare.local"


def new_id() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return f"NM-{raw[:4]}-{raw[4:8]}-{raw[8:]}"


class IdRegistry:
    def __init__(self, paths: Paths, clock=time.time) -> None:
        self.file = paths.state_dir / "account-ids.json"
        self.clock = clock

    def _load(self) -> dict:
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data.setdefault("accounts", {})
        data.setdefault("retired", {})
        return data

    def _save(self, data: dict) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o644)
        tmp.replace(self.file)

    def ensure(self, name: str) -> str:
        data = self._load()
        rec = data["accounts"].get(name)
        if rec:
            return rec["id"]
        used = {r["id"] for r in data["accounts"].values()} | set(data["retired"])
        nid = new_id()
        while nid in used:
            nid = new_id()
        data["accounts"][name] = {"id": nid, "created": int(self.clock())}
        self._save(data)
        return nid

    def get(self, name: str) -> str | None:
        rec = self._load()["accounts"].get(name)
        return rec["id"] if rec else None

    def find(self, nid: str) -> str | None:
        data = self._load()
        for name, rec in data["accounts"].items():
            if rec["id"] == nid:
                return name
        return None

    def retire(self, name: str) -> None:
        data = self._load()
        rec = data["accounts"].pop(name, None)
        if rec:
            data["retired"][rec["id"]] = {"name": name, "retired": int(self.clock())}
            self._save(data)

    @staticmethod
    def address(name: str) -> str:
        return f"{name}@{MAIL_DOMAIN}"
