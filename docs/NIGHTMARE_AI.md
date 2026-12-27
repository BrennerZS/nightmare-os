# NIGHTMARE AI

Implemented: tool registry with risk levels (read, change, privileged); parameter validation (strict patterns, no leading dash, exact key set); role gate for privileged tools (owner or admin); human confirmation for change and privileged tools; commands built as argument lists and never passed to a shell; timeouts; hash-chained audit log (0600) that records denials too; user-controlled memory (0600, list and forget); provider interface with a null provider that says no model is configured; two offline intents (failed services, disk usage).

Reserved: tool names beginning with `shell.`, `security.disable`, `audit.disable`, `audit.clear` or `policy.weaken` cannot be registered, so the assistant cannot be given a way to switch off the security architecture through the registry. This is a registry rule; it does not stop code outside the registry.

Not implemented: any model, cloud provider, local model runner, voice, task planner, context manager, desktop integration, rollback. Status line: NIGHTMARE AI - PARTIAL: Night (offline retrieval), not a language model.

Tests: tests/sovereign/test_new_packages.py.


## Night, o assistente offline (v0.7, parte 3)

Estado: IMPLEMENTED (recuperação de texto) e PARTIAL (como "IA"). Testado com testes automatizados; não testado em boot real.

O que é: um buscador BM25 sobre a documentação do projeto (base gerada por `scripts/gen_knowledge.py`) mais as notas que o usuário ensina. Responde com trechos que existem, cita a fonte e diz o nível de confiança. Se não achar, admite.
O que não é: não é um modelo de linguagem treinado, não "aprende" no sentido de treinar pesos e não sabe nada fora da documentação e das notas.
Aprender: `nightmare-ai learn "texto"` guarda uma nota privada (arquivo 0600, máximo 300 caracteres); `nightmare-ai notes` lista e `nightmare-ai notes forget N` apaga.
Uso: `nightmare-ai gui` (janela de conversa em 127.0.0.1 com token), `nightmare-ai know PERGUNTA` (terminal). Atalho: "Night — Assistente".
Segurança: Night só sugere comandos; nunca executa. A execução controlada com confirmação continua separada (`nightmare-ai run`).
Modelo local opcional: com `NIGHTMARE_LLM_URL=http://127.0.0.1:11434` os trechos achados são enviados a um Ollama local para reescrita. Somente loopback. NÃO testado com um modelo real, apenas com simulação.

## Owner Console visual (v0.7, parte 3)

`sudo nightmare-owner gui`: visão geral somente leitura (contas, Nightmare IDs, papéis, MFA, cadeia de auditoria, eventos recentes). A autorização (papel e MFA, conforme a política) acontece no terminal antes de o servidor subir; o servidor escuta só em 127.0.0.1 com token; qualquer método diferente de GET devolve 405. Alterações continuam no terminal. Não há senha fixa nem portão de senha em JavaScript, porque isso seria segurança aparente.
