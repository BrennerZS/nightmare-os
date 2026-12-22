# Relatório de auditoria: fundação do NIGHTMARE OS 0.1.0-dev

Data: 2026-12-22. Regra deste relatório: nada é marcado "Bom" sem evidência executada. Código criado não é funcionalidade testada.

## Resumo

* **Existe e foi testado:** pipeline de montagem do perfil, validador, portão de 5 GB, identidade/MFA/Owner Console, tema de boot, scripts de build com substitutos.
* **Não existe ainda:** nenhuma ISO real. O sandbox não alcança os mirrors do Arch/BlackArch, não tem Docker nem `/dev/kvm`.
* **Testes automatizados:** 309 (307 rápidos + 2 de GRUB em QEMU), todos passando na última execução completa; shellcheck limpo em 15 scripts.

## Tabela por área

| Funcionalidade | Existência | Qualidade | Evidência | Teste executado | Problemas | Prioridade |
| --- | --- | --- | --- | --- | --- | --- |
| 1. Repositório novo e independente | Existe | Bom | Histórico git próprio; `scripts/check-independence.sh` | Guarda de independência (teste + CI) | Nenhum conhecido | Baixa |
| 2. Auditoria inicial do ambiente | Existe | Bom | `docs/ENVIRONMENT-AUDIT.md` | Observação direta | Tamanhos de ISO do BlackArch vêm de cache de 2023 | Baixa |
| 3. Estratégia BlackArch | Existe | Médio | `docs/BLACKARCH-STRATEGY.md`, `packages/manifest.json` (6 verificadas na fonte, 28 indiretas, 29 não verificadas) | Testes de manifesto e de assinatura (setup com fakes) | Existência dos pacotes não confirmada nos repositórios reais; licenças de nmap e Burp pendentes | Alta |
| 4. Perfil Archiso | Existe | Médio | Perfil gerado e validado para dev, production/wizard e production/individual com zero achados | `tests/integration`, `tests/build/test_profile.py` | Nunca passou pelo `mkarchiso` real; âncoras PAM e hook de finalização não verificados em pacotes reais | Alta |
| 5. Listas de pacotes | Existe | Médio | `packages/tiers/*`, 165 linhas | Composição, duplicatas, lista proibida de IA | Nomes não verificados nos repositórios; tamanho total desconhecido | Alta |
| 6. Boot inicial (menus GRUB/syslinux) | Existe | Bom para o menu do GRUB; Não avaliado para syslinux | Capturas `docs/evidence/grub-uefi.png` e `grub-bios.png` do GRUB real com nossos arquivos | QEMU com OVMF e BIOS | Sem kernel: só o menu foi exibido; syslinux nunca renderizado | Alta |
| 7. LiveBoot completo | Existe só como configuração | Não avaliado | n/a | Nenhum | Depende de ISO real | Alta |
| 8. Terminal | Existe (prompt, banner, ambiente) | Médio | Banner testado em 3 idiomas/modos e largura de 80 colunas | `tests/identity` | Não executado em sistema vivo | Média |
| 9. Autenticação básica | Existe | Bom na biblioteca/CLI; Médio na pilha PAM | Contas via shadow-utils real em raiz falsa; TOTP aceito pelo `pam_google_authenticator` real | 125 testes de identidade, 3 de compatibilidade PAM | Âncoras PAM testadas só com fixtures escritas de memória; ordem do hook de sessão e `initgroups` não verificadas | Alta |
| 10. Nightmare Owner | Existe | Bom (console); Não avaliado (FIDO2) | Fluxos com RBAC, MFA, confirmação, trilha de auditoria encadeada | `tests/identity/test_cli.py` | FIDO2 só com ferramenta falsa; operador/analista não conseguem se inscrever em MFA sozinhos | Média |
| 11. Identidade visual | Existe | Bom (GRUB/syslinux); Não avaliado (Plymouth) | Paleta exata, contraste WCAG, renderização no GRUB real | `tests/boot/test_branding.py` | Tema Plymouth nunca carregado; licença da fonte a confirmar | Média |
| 12. Script de build | Existe | Médio | `scripts/build.sh` falha em cada etapa ruim | Testes com `mkarchiso`, `pacman`, `gpg` falsos | `mkarchiso` real nunca executado; `build-in-docker.sh` e o workflow não foram executados | Alta |
| 13. Limite de 5 GB | Existe | Bom (mecanismo); Não avaliado (ISO real) | Limite inclusivo, 5.000.000.001 bytes reprova, sem checksum para ISO rejeitada | Testes de limite e de pipeline | Tamanho real da ISO desconhecido (estimativa sem medição) | Alta |
| 14. Testes em VM | Parcial | Médio | GRUB UEFI e BIOS no QEMU | 2 testes `qemu` | Sem boot de kernel; sem KVM (emulação lenta) | Alta |
| 15. Documentação | Existe | Médio | `docs/`, READMEs de módulo conferidos por teste | Teste de coerência dos módulos | Faltam guias de uso final e de solução de problemas | Média |
| Persistência criptografada | Existe | Médio | `nightmare-persist` com recusas de segurança | 5 testes só com caminhos temporários | Criptografia real não exercitada; integração com o live não existe | Média |
| Módulos futuros (governo, inteligência, forense, industrial, labs, GNSS, SOC, jogos, loja, IA) | Só README com regras | n/a | `*/README.md` marcados PLANNED | Teste de coerência com `nightmare modules` | Nada implementado, de propósito | Fase 2 |

## Defeitos encontrados e corrigidos durante o desenvolvimento

1. Códigos de recuperação com zero à esquerda eram rejeitados pelo módulo PAM real (lidos como octal). Achado por teste intermitente; corrigido e coberto por teste.
2. `chgrp` resolvia nomes de grupo no sistema hospedeiro em vez da raiz alvo; passou a usar GID numérico.
3. O pytest ignorava `tests/build` silenciosamente; corrigido em `pytest.ini`.
4. O validador acusava o hash do modo individual; passou a usar `build-info.json` como fonte de verdade.
5. Linhas do banner passavam de 80 colunas; agora quebram.
6. A marca inicial lembrava um logotipo conhecido e o corte laranja vazava; redesenhada (lua e corte).
7. Elementos do tema GRUB desalinhavam em telas 4:3; passaram a ser componentes posicionados relativamente.

## Defeitos e riscos abertos

* Nenhuma ISO real; todo o caminho `mkarchiso` é não testado.
* `ParallelDownloads`, ordem do hook `plymouth` no initramfs, tamanho da imagem fallback e compatibilidade com Ventoy: não verificados.
* Dependência de uma fonte cuja licença declarada diverge do upstream (L-3).
* A licença do projeto (GPL-3.0-or-later) é proposta, aguarda confirmação do dono.

## Próximas ações

1. Rodar `scripts/build.sh` em uma máquina Arch (ou o workflow `build-iso`) e anexar o log e o relatório de pacotes.
2. Corrigir o que o primeiro build real revelar; só então atualizar as notas "Não avaliado".
3. Boot da ISO em VM com KVM: kernel, Plymouth, login, troca de senha do `Secret`, MFA.
4. Resolver L-1 a L-3.
