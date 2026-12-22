"""HOTP (RFC 4226), TOTP (RFC 6238) and the secret-file format of pam_google_authenticator.

The same file is read by the PAM module at login/sudo and by the Owner Console, so a code
accepted in one place is not accepted again in the other (DISALLOW_REUSE, RFC 6238 5.2).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from dataclasses import dataclass, field
from urllib.parse import quote

STEP = 30
_ALGOS = {"sha1": hashlib.sha1, "sha256": hashlib.sha256, "sha512": hashlib.sha512}


def hotp(secret: bytes, counter: int, digits: int = 6, algo: str = "sha1") -> str:
    if counter < 0:
        raise ValueError("counter must be >= 0")
    digest = hmac.new(secret, struct.pack(">Q", counter), _ALGOS[algo]).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10**digits)).zfill(digits)


def totp(secret: bytes, now: float, step: int = STEP, digits: int = 6, algo: str = "sha1", t0: int = 0) -> str:
    return hotp(secret, int((now - t0) // step), digits, algo)


def new_secret(nbytes: int = 20) -> bytes:
    return secrets.token_bytes(nbytes)


def b32encode(secret: bytes) -> str:
    return base64.b32encode(secret).decode("ascii").rstrip("=")


def b32decode(text: str) -> bytes:
    cleaned = re.sub(r"[\s-]", "", text).upper()
    cleaned += "=" * (-len(cleaned) % 8)
    return base64.b32decode(cleaned)


def otpauth_uri(secret_b32: str, account: str, issuer: str = "Nightmare OS") -> str:
    label = quote(f"{issuer}:{account}", safe="")
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer, safe='')}&algorithm=SHA1&digits=6&period={STEP}"


def generate_scratch_codes(count: int = 5) -> list[str]:
    """Eight-digit single-use recovery codes (the pam_google_authenticator format).

    The range excludes a leading zero on purpose: pam_google_authenticator parses the stored line
    with strtol base 0, so "09121528" would be read as (invalid) octal and never match. Found by a
    flaky compatibility test, not by reading the module source.
    """
    codes: list[str] = []
    while len(codes) < count:
        code = str(10_000_000 + secrets.randbelow(90_000_000))
        if code not in codes:
            codes.append(code)
    return codes


@dataclass
class GoogleAuthFile:
    """Parsed ~/.google_authenticator style file."""

    secret_b32: str
    window_size: int = 3
    rate_limit: tuple[int, int] = (3, 30)
    rate_times: list[int] = field(default_factory=list)
    used_counters: list[int] = field(default_factory=list)
    scratch_codes: list[str] = field(default_factory=list)
    totp_mode: bool = True

    @classmethod
    def create(cls, scratch: int = 5) -> GoogleAuthFile:
        return cls(secret_b32=b32encode(new_secret()), scratch_codes=generate_scratch_codes(scratch))

    @classmethod
    def parse(cls, text: str) -> GoogleAuthFile:
        lines = text.splitlines()
        if not lines or not re.fullmatch(r"[A-Z2-7]{16,}", lines[0].strip()):
            raise ValueError("first line must be the base32 secret")
        obj = cls(secret_b32=lines[0].strip(), totp_mode=False)
        for line in lines[1:]:
            if line.startswith('" '):
                parts = line[2:].split()
                if not parts:
                    continue
                key, args = parts[0], parts[1:]
                if key == "WINDOW_SIZE" and args:
                    obj.window_size = int(args[0])
                elif key == "RATE_LIMIT" and len(args) >= 2:
                    obj.rate_limit = (int(args[0]), int(args[1]))
                    obj.rate_times = [int(x) for x in args[2:]]
                elif key == "DISALLOW_REUSE":
                    obj.used_counters = [int(x) for x in args]
                elif key == "TOTP_AUTH":
                    obj.totp_mode = True
            elif re.fullmatch(r"\d{8}", line.strip()):
                obj.scratch_codes.append(line.strip())
        return obj

    def render(self) -> str:
        out = [self.secret_b32]
        out.append(f'" RATE_LIMIT {self.rate_limit[0]} {self.rate_limit[1]}' + "".join(f" {x}" for x in self.rate_times))
        out.append(f'" WINDOW_SIZE {self.window_size}')
        out.append('" DISALLOW_REUSE' + "".join(f" {x}" for x in self.used_counters))
        out.append('" TOTP_AUTH')
        out.extend(self.scratch_codes)
        return "\n".join(out) + "\n"

    @property
    def secret(self) -> bytes:
        return b32decode(self.secret_b32)

    def verify(self, code: str, now: float | None = None) -> str | None:
        """Check a code. Returns 'totp', 'scratch' or None. Mutates replay/scratch state."""
        code = code.strip().replace(" ", "")
        now = time.time() if now is None else now
        if re.fullmatch(r"\d{8}", code):
            for stored in list(self.scratch_codes):
                if hmac.compare_digest(stored, code):
                    self.scratch_codes.remove(stored)
                    return "scratch"
            return None
        if not re.fullmatch(r"\d{6}", code):
            return None
        current = int(now // STEP)
        radius = max(0, (self.window_size - 1) // 2)
        matched: int | None = None
        for counter in range(current - radius, current + radius + 1):
            if counter >= 0 and hmac.compare_digest(hotp(self.secret, counter), code):
                matched = counter
        if matched is None or matched in self.used_counters:
            return None
        self.used_counters = [c for c in self.used_counters if c >= current - radius - 1] + [matched]
        return "totp"
