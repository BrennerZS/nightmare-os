"""GitHub section of the store: search public repositories and clone one on request.

Rules: public API only, no token stored, nothing is built or executed after a clone, and the
clone itself needs a typed confirmation in the terminal. Code from GitHub is third-party code.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

API = "https://api.github.com/search/repositories"
FULL_NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")
NOTICE = ("Codigo de terceiros: leia o README e o codigo antes de executar qualquer coisa. "
          "A loja apenas baixa os arquivos; nada e compilado nem executado automaticamente.")


class GithubError(Exception):
    pass


def valid_full_name(name: str) -> bool:
    return bool(FULL_NAME_RE.match(name)) and ".." not in name and not name.endswith(".git")


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "nightmare-store"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 - fixed https host, see search()
            return resp.read(2_000_000)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise GithubError("limite de consultas do GitHub atingido; tente novamente em alguns minutos") from exc
        raise GithubError(f"o GitHub respondeu com erro {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GithubError("sem conexao com o GitHub") from exc


def search(query: str, sort: str = "stars", page: int = 1, fetch: Callable[[str], bytes] | None = None) -> list[dict]:
    q = query.strip()
    if not q or len(q) > 100:
        raise GithubError("informe uma busca de ate 100 caracteres")
    if sort not in ("stars", "updated", "best-match"):
        sort = "stars"
    params = {"q": q, "per_page": "20", "page": str(max(1, min(page, 10)))}
    if sort != "best-match":
        params["sort"] = sort
    url = API + "?" + urllib.parse.urlencode(params)
    try:
        data = json.loads((fetch or _http_get)(url))
    except ValueError as exc:
        raise GithubError("resposta invalida do GitHub") from exc
    out = []
    for item in data.get("items", []):
        full = str(item.get("full_name", ""))
        if not valid_full_name(full):
            continue
        out.append({
            "full_name": full,
            "description": str(item.get("description") or "")[:300],
            "stars": int(item.get("stargazers_count") or 0),
            "language": item.get("language") or "",
            "license": ((item.get("license") or {}).get("spdx_id") or ""),
            "updated": str(item.get("pushed_at") or "")[:10],
            "archived": bool(item.get("archived")),
            "url": f"https://github.com/{full}",
        })
    return out


def clone_command(full_name: str, dest_root: str) -> list[str]:
    if not valid_full_name(full_name):
        raise GithubError("nome de repositorio invalido")
    owner, repo = full_name.split("/")
    return ["git", "clone", "--depth", "1", "--", f"https://github.com/{full_name}", f"{dest_root}/{owner}__{repo}"]


# ---- releases -------------------------------------------------------------------------------------------------

MAX_ASSET_BYTES = 1_500_000_000


def latest_release(full_name: str, fetch: Callable[[str], bytes] | None = None) -> dict | None:
    """Latest published release (never drafts) or None when the repository has none."""
    if not valid_full_name(full_name):
        raise GithubError("nome de repositorio invalido")
    url = f"https://api.github.com/repos/{full_name}/releases/latest"
    try:
        data = json.loads((fetch or _http_get)(url))
    except GithubError as exc:
        if "erro 404" in str(exc):
            return None
        raise
    except ValueError as exc:
        raise GithubError("resposta invalida do GitHub") from exc
    prefix = f"https://github.com/{full_name}/releases/download/"
    assets = []
    for a in data.get("assets", []):
        u = str(a.get("browser_download_url", ""))
        if u.startswith(prefix) and "/" not in u[len(prefix):].split("/", 1)[-1]:
            assets.append({"name": str(a.get("name", "")), "size": int(a.get("size") or 0), "url": u})
    return {"tag": str(data.get("tag_name", "")), "name": str(data.get("name") or ""), "assets": assets, "page": str(data.get("html_url", ""))}


def safe_filename(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._+-]", "_", name.split("/")[-1])[:120].lstrip(".")
    return base or "download"
