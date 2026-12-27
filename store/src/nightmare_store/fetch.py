"""HTTPS downloads with a size cap. Only https is accepted; redirects stay on https."""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path
from typing import Callable

Opener = Callable[[str], "object"]


class DownloadError(Exception):
    pass


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        if not newurl.startswith("https://"):
            raise DownloadError("redirecionamento para endereco nao seguro")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str, dest: Path, max_bytes: int, open_url: Opener | None = None,
             progress: Callable[[int, int], None] | None = None) -> tuple[int, str]:
    """Streams url into dest. Returns (bytes, sha256). Removes the partial file on any failure."""
    if not url.startswith("https://"):
        raise DownloadError("somente https")
    opener = open_url or urllib.request.build_opener(_HttpsOnly).open
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    total = 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "nightmare-store"}) if open_url is None else url
        with opener(req) as resp, tmp.open("wb") as out:  # type: ignore[attr-defined]
            size = int(getattr(resp, "headers", {}).get("Content-Length") or 0) if hasattr(resp, "headers") else 0
            if size and size > max_bytes:
                raise DownloadError(f"arquivo maior que o limite ({max_bytes // 1_000_000} MB)")
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise DownloadError(f"arquivo maior que o limite ({max_bytes // 1_000_000} MB)")
                h.update(chunk)
                out.write(chunk)
                if progress:
                    progress(total, size)
        tmp.replace(dest)
    except DownloadError:
        tmp.unlink(missing_ok=True)
        raise
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise DownloadError(f"falha no download: {exc}") from exc
    return total, h.hexdigest()
