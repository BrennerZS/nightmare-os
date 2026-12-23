"""Public-source registry. A source exists only with provenance: publisher, https URL, terms of use.
Fetched files are stored with date, hash and terms. No restricted databases, no credentials in URLs."""

from __future__ import annotations

import hashlib
import re
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from .common import read_json, write_json

ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
Fetcher = Callable[[str], bytes]


class SourceError(ValueError):
    pass


def default_fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "nightmare-os-gov/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - scheme is validated to https before
        return resp.read(50_000_000)


def check_url(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not u.hostname:
        raise SourceError("only https URLs are accepted")
    if u.username or u.password:
        raise SourceError("URLs with credentials are refused: private or restricted sources are out of scope")
    return url


class Registry:
    def __init__(self, base: Path, fetch: Fetcher = default_fetch, now: Callable[[], datetime] | None = None):
        self.base, self.fetch = base, fetch
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.file = base / "sources.json"

    def sources(self) -> dict:
        return read_json(self.file, {})  # type: ignore[return-value]

    def add(self, sid: str, *, publisher: str, url: str, terms: str, terms_url: str = "") -> None:
        if not ID.match(sid):
            raise SourceError("source id must be lowercase letters, digits and '-'")
        for label, value in (("publisher", publisher), ("terms", terms)):
            if not value.strip():
                raise SourceError(f"{label} is required: a source without provenance is refused")
        data = self.sources()
        if sid in data:
            raise SourceError(f"source {sid!r} already exists")
        data[sid] = {"publisher": publisher.strip(), "url": check_url(url), "terms": terms.strip(), "terms_url": terms_url, "added": self.now().date().isoformat()}
        write_json(self.file, data)

    def retrieve(self, sid: str) -> Path:
        src = self.sources().get(sid)
        if src is None:
            raise SourceError(f"unknown source {sid!r}: register it first (with publisher and terms)")
        body = self.fetch(check_url(src["url"]))
        stamp = self.now()
        digest = hashlib.sha256(body).hexdigest()
        out = self.base / "data" / sid / f"{stamp.strftime('%Y%m%dT%H%M%SZ')}-{digest[:12]}.bin"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(body)
        out.chmod(0o440)
        write_json(out.with_suffix(".provenance.json"), {"source": sid, "publisher": src["publisher"], "url": src["url"], "terms": src["terms"], "terms_url": src["terms_url"], "retrieved_utc": stamp.isoformat(), "sha256": digest, "bytes": len(body)})
        return out
