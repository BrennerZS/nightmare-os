"""Temporary-credential planning and password hashing for image builds.

The development edition ships the PUBLIC temporary account required by the project
brief (user Secret, password Legion). Because the password is public it is never
used for remote authentication, and the image forces a change at first login.
Production images ship no default credentials at all.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import string
import subprocess
from dataclasses import dataclass

DEV_USER = "Secret"
DEV_PASSWORD = "Legion"
SALT_CHARS = string.ascii_letters + string.digits + "./"
SALT_LEN = 16
# No look-alike characters (0/O, 1/l/I) so a printed temporary password can be typed reliably.
_PW_ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789-_=+"
_HASH_RE = re.compile(r"^\$6\$[A-Za-z0-9./]{1,16}\$[A-Za-z0-9./]{86}$")


class CredentialError(RuntimeError):
    pass


@dataclass(frozen=True)
class CredentialPlan:
    mode: str  # "none" | "static-dev" | "individual"
    user: str | None
    password: str | None  # plaintext, only for static-dev / individual; never logged by callers
    password_hash: str | None

    @property
    def has_account(self) -> bool:
        return self.mode != "none"


def make_salt(seed: str | None = None) -> str:
    """16 salt characters; deterministic when a seed is given (reproducible dev builds)."""
    if seed is None:
        return "".join(secrets.choice(SALT_CHARS) for _ in range(SALT_LEN))
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return "".join(SALT_CHARS[b % len(SALT_CHARS)] for b in digest[:SALT_LEN])


def hash_password(password: str, salt: str, openssl: str = "openssl") -> str:
    """SHA-512 crypt ($6$) via 'openssl passwd -6 -stdin' (password never appears in argv)."""
    if not re.fullmatch(r"[A-Za-z0-9./]{1,16}", salt):
        raise CredentialError("salt must be 1-16 chars from [A-Za-z0-9./]")
    if "\n" in password or "\x00" in password:
        raise CredentialError("password must not contain newlines or NUL")
    try:
        proc = subprocess.run(
            [openssl, "passwd", "-6", "-salt", salt, "-stdin"],
            input=password + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise CredentialError("openssl is required to hash passwords") from exc
    out = proc.stdout.strip()
    if proc.returncode != 0 or not _HASH_RE.match(out):
        raise CredentialError(f"openssl passwd failed: {proc.stderr.strip() or out!r}")
    return out


def generate_temp_password(length: int = 20) -> str:
    """Random temporary password with at least one lower, upper, digit and symbol."""
    if length < 16:
        raise CredentialError("temporary passwords must be at least 16 characters")
    classes = [
        string.ascii_lowercase.replace("l", ""),
        string.ascii_uppercase.replace("I", "").replace("O", ""),
        "23456789",
        "-_=+",
    ]
    chars = [secrets.choice(c) for c in classes]
    chars += [secrets.choice(_PW_ALPHABET) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def plan_credentials(
    edition: str,
    production_mode: str = "wizard",
    *,
    seed: str | None = None,
    openssl: str = "openssl",
) -> CredentialPlan:
    """Decide which temporary credentials, if any, an image carries."""
    if edition == "dev":
        return CredentialPlan(
            "static-dev",
            DEV_USER,
            DEV_PASSWORD,
            hash_password(DEV_PASSWORD, make_salt(seed or "nightmare-dev"), openssl),
        )
    if edition != "production":
        raise CredentialError(f"unknown edition: {edition!r}")
    if production_mode == "wizard":
        return CredentialPlan("none", None, None, None)
    if production_mode == "individual":
        password = generate_temp_password()
        return CredentialPlan("individual", "owner", password, hash_password(password, make_salt(), openssl))
    raise CredentialError(f"unknown production mode: {production_mode!r}")
