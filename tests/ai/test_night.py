import json
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai-future/src"))
from nightmare_ai import knowledge as kn  # noqa: E402
from nightmare_ai import webui  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CH = [
    {"source": "docs/STORE.md", "title": "Loja", "text": "A loja Nightmare instala ferramentas do BlackArch com pacman e pede confirmação antes de instalar."},
    {"source": "docs/BOOT.md", "title": "Boot", "text": "O boot usa Plymouth e módulos de GPU antecipados para evitar a tela piscando."},
    {"source": "docs/ID.md", "title": "Contas", "text": "Cada conta recebe um Nightmare ID no formato NM-XXXX-XXXX-XXXX que nunca é reutilizado."},
]


def test_retrieval_ranks_right_chunk():
    idx = kn.Index(CH)
    assert idx.search("como instalar ferramentas na loja")[0][1]["source"] == "docs/STORE.md"
    assert idx.search("tela piscando no boot")[0][1]["source"] == "docs/BOOT.md"


def test_accents_and_synonyms():
    assert kn.Index(CH).search("identificador da conta")[0][1]["source"] == "docs/ID.md"


def test_unknown_question_admits_it():
    r = kn.answer("receita de bolo de cenoura", kn.Index(CH))
    assert r["confidence"] == "nenhuma" and r["sources"] == []


def test_answer_cites_sources_and_suggests_commands_only():
    r = kn.answer("quero instalar uma ferramenta", kn.Index(CH))
    assert r["sources"] and "nightmare-store gui" in r["commands"]


def test_llm_hook_used_and_falls_back():
    idx = kn.Index(CH)
    assert kn.answer("loja instalar", idx, lambda p: "texto do modelo")["llm"] is True
    def boom(p): raise OSError("down")
    r = kn.answer("loja instalar", idx, boom)
    assert r["llm"] is False and "Encontrei" in r["answer"]


def test_llm_only_loopback(monkeypatch):
    monkeypatch.setenv("NIGHTMARE_LLM_URL", "https://example.com")
    assert kn.llm_from_env() is None
    monkeypatch.setenv("NIGHTMARE_LLM_URL", "http://127.0.0.1:11434")
    out = kn.llm_from_env(lambda u, b: json.dumps({"response": "oi"}).encode())("x")
    assert out == "oi"


def test_notes_roundtrip_private_and_forget(tmp_path):
    n = kn.Notes(tmp_path / "s" / "notes.jsonl")
    n.add("meu projeto fica em ~/Projetos/x")
    assert (n.path.stat().st_mode & 0o777) == 0o600
    assert kn.Index(n.chunks()).search("onde fica meu projeto")
    n.forget(1)
    assert n.list() == []
    with pytest.raises(ValueError):
        n.add("x" * 400)


@pytest.fixture
def server(tmp_path):
    srv, tok = webui.make_server(tmp_path, token="tok", base=CH)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/tok/"
    srv.shutdown()


def post(url, body, hdr=True):
    h = {"Content-Type": "application/json"}
    if hdr:
        h["X-Nightmare"] = "1"
    return urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), h))


def test_web_ask_learn_forget(server):
    assert b"Night" in urllib.request.urlopen(server).read()
    r = json.load(post(server + "api/ask", {"q": "como funciona o Nightmare ID"}))
    assert r["sources"][0]["source"] == "docs/ID.md"
    assert json.load(post(server + "api/learn", {"text": "a senha do wifi fica no cofre"}))["count"] == 1
    assert len(json.load(urllib.request.urlopen(server + "api/notes"))["notes"]) == 1
    post(server + "api/forget", {"n": 1})
    assert json.load(urllib.request.urlopen(server + "api/notes"))["notes"] == []


def test_web_rejects_bad_token_and_missing_header(server):
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(server.replace("/tok/", "/bad/"))
    with pytest.raises(urllib.error.HTTPError):
        post(server + "api/ask", {"q": "x"}, hdr=False)


def test_knowledge_file_is_fresh_and_has_no_dev_password():
    assert subprocess.run([sys.executable, str(ROOT / "scripts/gen_knowledge.py"), "--check"]).returncode == 0
    data = (ROOT / "ai-future/airootfs/usr/share/nightmare/knowledge/knowledge.json").read_text()
    assert "Legion" not in data and json.loads(data)["count"] > 50


def test_cli_know_and_learn(tmp_path, capsys):
    from nightmare_ai.cli import main
    assert main(["--state", str(tmp_path), "learn", "teste de nota"]) == 0
    assert main(["--state", str(tmp_path), "notes"]) == 0
    assert "teste de nota" in capsys.readouterr().out
