"""General edition: security tools are released on request (the owner is contacted on WhatsApp).

The owner signs "NIGHTMARE-ID|YYYY-MM-DD" with an Ed25519 key that never lives in the image or the repository;
the image only carries the public key. This is an access step of the Nightmare Store, NOT technical enforcement:
this is Linux, and whoever has sudo can still use pacman directly. No configuration file means no gate.
"""

from __future__ import annotations

import base64
import datetime as dt
import getpass
import hashlib
import hmac
import json
import re
import subprocess
import tempfile
from pathlib import Path

CONFIG = Path("/etc/nightmare/access.json")
PUBKEY = Path("/etc/nightmare/access.pub")
GRANT = Path("/var/lib/nightmare/access-grant")
IDS = Path("/var/lib/nightmare/account-ids.json")
MENU_HIDDEN = Path("/usr/share/nightmare/arsenal-menu")  # security entries wait here until released
MENU_APPS = Path("/usr/share/applications")
REASON = "liberada sob solicitacao: peca o codigo pelo WhatsApp (veja 'nightmare-store access')"


def config(path: Path | None = None) -> dict:
    try:
        data = json.loads((path or CONFIG).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def my_id(user: str | None = None) -> str:
    try:
        return json.loads(IDS.read_text(encoding="utf-8"))["accounts"][user or getpass.getuser()]["id"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def whatsapp_url(cfg: dict, nid: str) -> str:
    number = re.sub(r"\D", "", str(cfg.get("whatsapp", "")))
    if len(number) < 10:
        return ""
    from urllib.parse import quote

    return f"https://wa.me/{number}?text=" + quote(f"Ola! Quero acesso as ferramentas de seguranca do Nightmare OS. Meu Nightmare ID: {nid or '(sem ID)'}")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def verify(code: str, pubkey: Path | None = None, today: dt.date | None = None) -> str:
    """Returns the Nightmare ID the code was issued for; raises ValueError with the reason otherwise."""
    pubkey = pubkey or PUBKEY
    if not pubkey.is_file():
        raise ValueError("esta imagem ainda nao tem a chave publica do dono; a liberacao nao e possivel")
    try:
        body, sig = code.strip().split(".")
        payload, signature = _unb64(body), _unb64(sig)
        nid, until = payload.decode("ascii").split("|")
        expires = dt.date.fromisoformat(until)
    except (ValueError, UnicodeDecodeError):
        raise ValueError("codigo em formato invalido") from None
    with tempfile.TemporaryDirectory() as d:
        p, s = Path(d) / "p", Path(d) / "s"
        p.write_bytes(payload)
        s.write_bytes(signature)
        ok = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(pubkey), "-rawin", "-in", str(p), "-sigfile", str(s)],
                            capture_output=True, check=False).returncode == 0
    if not ok:
        raise ValueError("assinatura invalida")
    if expires < (today or dt.date.today()):
        raise ValueError(f"codigo vencido em {until}")
    return nid


def password_hash(cfg: dict | None = None) -> str:
    entry = (cfg if cfg is not None else config()).get("arsenal")
    return str(entry.get("hash", "")) if isinstance(entry, dict) else ""


def password_ok(password: str) -> bool:
    """The Arsenal password, stored only as a salted PBKDF2 hash. Whoever is told the password gets in."""
    entry = config().get("arsenal")
    try:
        salt, rounds = bytes.fromhex(entry["salt"]), int(entry["iterations"])
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds).hex()
        return hmac.compare_digest(digest, str(entry["hash"]))
    except (KeyError, TypeError, ValueError):
        return False


def locked(sources: list[str], user: str | None = None) -> bool:
    if config().get("security_tools") != "on-request" or "arch-official" in sources:
        return False
    try:
        grant = GRANT.read_text(encoding="utf-8").strip()
        if password_hash() and grant == "arsenal:" + password_hash():
            return False  # only root writes the grant, after the password was checked
        nid = verify(grant)
    except (OSError, ValueError):
        return True
    # pkexec runs the install as root; the grant is per machine and was checked against a local ID when saved.
    return not nid


def local_ids() -> set[str]:
    try:
        return {v["id"] for v in json.loads(IDS.read_text(encoding="utf-8"))["accounts"].values()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set()


def reveal_menu(hidden: Path | None = None, apps: Path | None = None) -> int:
    """Puts the security entries in the application menu (root, after the release). Returns how many were added."""
    added = 0
    for entry in sorted((hidden or MENU_HIDDEN).glob("*.desktop")):
        target = (apps or MENU_APPS) / entry.name
        if not target.exists():
            target.symlink_to(entry)
            added += 1
    return added


def unlock(code: str) -> str:
    """Accepts the Arsenal password or a signed code; returns who it was released for."""
    if password_ok(code):
        grant, who = "arsenal:" + password_hash(), "este computador"
    else:
        who = verify(code)
        if who not in local_ids():
            raise ValueError("este codigo foi emitido para outro Nightmare ID")
        grant = code.strip()
    GRANT.parent.mkdir(parents=True, exist_ok=True)
    GRANT.write_text(grant + "\n", encoding="utf-8")
    GRANT.chmod(0o644)
    reveal_menu()
    return who
