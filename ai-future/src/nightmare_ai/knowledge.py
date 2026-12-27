"""Night, the offline knowledge assistant of Nightmare OS.

What it is: a search engine over the project's own documentation (and over notes the user teaches it), with a
small answer composer. It is NOT a language model. It cannot invent facts: every answer is made of passages that
exist in the knowledge base, shown with their source. If nothing matches well, it says so.
What it never does: run commands. It may SUGGEST commands; the person runs them (the controlled executor in core.py
is a separate, confirmed path).
Optional: if NIGHTMARE_LLM_URL points to a local Ollama-style endpoint, the retrieved passages are sent to it to be
phrased more naturally. That path is untested against a real model.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Callable

KB_PATH = Path("/usr/share/nightmare/knowledge/knowledge.json")
STOP = set("a o as os um uma uns umas de do da dos das em no na nos nas por para com sem e ou que se ao aos como qual quais onde quando eu voce voces ele ela eles elas meu minha seu sua isso isto esse essa este esta ser estar ter tem foi sao era the of and to in is it for on".split())
SYNONYMS = {"senha": ["password", "credencial"], "instalar": ["install", "instalacao"], "loja": ["store"], "conta": ["usuario", "account"], "boot": ["inicializacao", "grub"],
            "atualizar": ["update", "atualizacao"], "apagar": ["delete", "remover"], "wifi": ["wireless", "wi-fi"], "painel": ["console", "panel"]}
NOTES_MAX = 300
STEMMED_SYN = {k[:5] if len(k) > 5 else k: v for k, v in SYNONYMS.items()}


def norm(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def stem(t: str) -> str:
    return t[:5] if len(t) > 5 and t.isalpha() else t


def tokens(text: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9][a-z0-9_.+-]*", norm(text)) if t not in STOP and len(t) > 1]


def expand(q: list[str]) -> list[str]:
    out = list(q)
    for t in q:
        out += [stem(norm(s)) for s in STEMMED_SYN.get(t, [])]
    return out


class Index:
    def __init__(self, chunks: list[dict]) -> None:
        self.chunks = chunks
        self.docs = [Counter(tokens(c["title"] + " " + c["title"] + " " + c["text"])) for c in chunks]
        self.len = [sum(d.values()) or 1 for d in self.docs]
        self.avg = sum(self.len) / max(1, len(self.len))
        df: Counter = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = max(1, len(chunks))
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 4) -> list[tuple[float, dict]]:
        q = expand(tokens(query))
        if not q:
            return []
        scored = []
        for i, d in enumerate(self.docs):
            s = 0.0
            for t in q:
                f = d.get(t, 0)
                if f:
                    s += self.idf.get(t, 0) * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * self.len[i] / self.avg))
            if s > 0:
                scored.append((s, self.chunks[i]))
        scored.sort(key=lambda x: -x[0])
        return scored[:k]


def load_base(path: Path = KB_PATH) -> list[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))["chunks"]
    except (OSError, ValueError, KeyError):
        return []


class Notes:
    """Things the person teaches Night. Private file, 0600; list and forget are always available."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _all(self) -> list[dict]:
        try:
            return [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]
        except (OSError, ValueError):
            return []

    def add(self, text: str) -> int:
        text = text.strip()
        if not text or len(text) > NOTES_MAX:
            raise ValueError(f"a nota precisa ter de 1 a {NOTES_MAX} caracteres")
        rows = self._all() + [{"text": text, "at": int(time.time())}]
        self._write(rows)
        return len(rows)

    def forget(self, n: int) -> None:
        rows = self._all()
        if not 1 <= n <= len(rows):
            raise IndexError("nota inexistente")
        del rows[n - 1]
        self._write(rows)

    def list(self) -> list[str]:
        return [r["text"] for r in self._all()]

    def _write(self, rows: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)

    def chunks(self) -> list[dict]:
        return [{"source": "nota sua", "title": f"Nota {i}", "text": t} for i, t in enumerate(self.list(), 1)]


COMMANDS = [
    (r"\b(instal\w*|baix\w*|adicion\w*)\b.*\b(ferramenta|pacote|app|programa|aplicativ\w*)", ["nightmare-store gui", "nightmare-store search NOME", "nightmare-store plan NOME"]),
    (r"\b(loja|store)\b", ["nightmare-store gui"]),
    (r"\b(tour|apresenta\w*|boas.vindas)\b", ["nightmare-tour"]),
    (r"\b(configura\w*|ajustes|settings)\b", ["nightmare-settings"]),
    (r"\b(nightmare id|id da conta|identificador)\b", ["sudo nightmare-owner users show NOME"]),
    (r"\b(owner|dono|conta|usuario|papel|mfa)\b", ["sudo nightmare-owner status", "sudo nightmare-owner users list"]),
    (r"\b(atualiz\w*|update)\b", ["sudo pacman -Syu"]),
    (r"\b(github|clonar|release)\b", ["nightmare-store gui   (aba GitHub)"]),
]


def suggest(query: str) -> list[str]:
    q = norm(query)
    for pat, cmds in COMMANDS:
        if re.search(pat, q):
            return cmds
    return []


def excerpt(text: str, query: str, width: int = 520) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= width:
        return text
    qs = set(expand(tokens(query)))
    best, pos = -1, 0
    for m in re.finditer(r"[^.!?]+[.!?]?", text):
        sc = sum(1 for t in tokens(m.group(0)) if t in qs)
        if sc > best:
            best, pos = sc, m.start()
    return ("... " if pos else "") + text[pos:pos + width].rstrip() + " ..."


def answer(query: str, index: Index, llm: Callable[[str], str] | None = None) -> dict:
    hits = index.search(query, 4)
    cmds = suggest(query)
    if not hits or hits[0][0] < 1.2:
        return {"answer": "Não encontrei isso na documentação que eu tenho. Tente outras palavras, ou me ensine com: nightmare-ai learn \"texto\".",
                "sources": [], "commands": cmds, "confidence": "nenhuma", "llm": False}
    top = hits[0][0]
    conf = "alta" if top > 6 else "média" if top > 3 else "baixa"
    parts = [f"{h[1]['title']}: {excerpt(h[1]['text'], query)}" for h in hits[:2]]
    text = "Encontrei isto na documentação:\n\n" + "\n\n".join(parts)
    used_llm = False
    if llm is not None:
        ctx = "\n\n".join(f"[{h[1]['source']} | {h[1]['title']}]\n{h[1]['text'][:900]}" for h in hits[:3])
        try:
            reply = llm(f"Responda em português do Brasil, de forma curta e formal, usando SOMENTE o contexto. Se não estiver no contexto, diga que não sabe.\n\nContexto:\n{ctx}\n\nPergunta: {query}\nResposta:")
            if reply.strip():
                text, used_llm = reply.strip(), True
        except Exception:  # noqa: BLE001 - the retrieval answer above is the fallback
            pass
    return {"answer": text, "sources": [{"source": h[1]["source"], "title": h[1]["title"]} for h in hits[:4]], "commands": cmds, "confidence": conf, "llm": used_llm}


def llm_from_env(post: Callable[[str, bytes], bytes] | None = None) -> Callable[[str], str] | None:
    url = os.environ.get("NIGHTMARE_LLM_URL", "")
    if not url.startswith(("http://127.0.0.1", "http://localhost")):
        return None  # only a model on this very machine; nothing leaves the computer
    model = os.environ.get("NIGHTMARE_LLM_MODEL", "llama3.2")

    def call(prompt: str) -> str:
        import urllib.request
        body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode()
        if post:
            return json.loads(post(url.rstrip("/") + "/api/generate", body)).get("response", "")
        req = urllib.request.Request(url.rstrip("/") + "/api/generate", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - loopback only, checked above
            return json.loads(r.read(1_000_000)).get("response", "")
    return call
