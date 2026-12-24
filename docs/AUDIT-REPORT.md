# Relatório de auditoria: fundação do NIGHTMARE OS 0.1.0-dev

Data: 2026-12-22. Regra deste relatório: nada é marcado "Bom" sem evidência executada. Código criado não é funcionalidade testada.

## Resumo

* **Existe e foi testado:** pipeline de montagem do perfil, validador, portão de 5 GB, identidade/MFA/Owner Console, tema de boot, scripts de build com substitutos.
* **Não existe ainda:** nenhuma ISO real. O sandbox não alcança os mirrors do Arch/BlackArch, não tem Docker nem `/dev/kvm`.
* **Testes automatizados:** 309 (307 rápidos + 2 de GRUB em QEMU), todos passando na última execução completa; shellcheck limpo em 14 scripts.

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
| 10. Nightmare Owner | Existe | Bom (console); Não avaliado (FIDO2) | Fluxos com RBAC, MFA, confirmação, trilha de auditoria encadeada | `tests/identity/test_cli.py` | FIDO2 só com ferramenta falsa; operador/analista não conseguem se inscrever em MFA sozinhos; `admin` tem sudo total e pode contornar o console (RBAC/MFA do console valem para o console, não para o root) | Média |
| 11. Identidade visual | Existe | Bom (GRUB/syslinux); Não avaliado (Plymouth) | Paleta exata, contraste WCAG, renderização no GRUB real | `tests/boot/test_branding.py` | Tema Plymouth nunca carregado; licença da fonte a confirmar | Média |
| 12. Script de build | Existe | Médio | `scripts/build.sh` falha em cada etapa ruim | Testes com `mkarchiso`, `pacman`, `gpg` falsos | `mkarchiso` real nunca executado; `build-in-docker.sh` e o workflow não foram executados | Alta |
| 13. Limite de 5 GB | Existe | Bom (mecanismo); Não avaliado (ISO real) | Limite inclusivo, 5.000.000.001 bytes reprova, sem checksum para ISO rejeitada | Testes de limite e de pipeline | Tamanho real da ISO desconhecido (estimativa sem medição) | Alta |
| 14. Testes em VM | Parcial | Médio | GRUB UEFI e BIOS no QEMU | 2 testes `qemu` | Sem boot de kernel; sem KVM (emulação lenta) | Alta |
| 15. Documentação | Existe | Médio | `docs/`, READMEs de módulo conferidos por teste | Teste de coerência dos módulos | Faltam guias de uso final e de solução de problemas | Média |
| Persistência criptografada | Existe | Médio | `nightmare-persist` com recusas de segurança | 5 testes só com caminhos temporários | Criptografia real não exercitada; integração com o live não existe | Média |
| Módulos operacionais (governo, inteligência, forense, industrial, labs, GNSS, SOC, jogos, loja, ferramentas sob demanda) | Existe (motor + CLI `nightmare-ops`, sem interface gráfica) | Médio | 24 testes offline em `tests/modules` com entradas sintéticas (pcap Modbus, NMEA, log sshd), `nft -c`, cadeia de custódia adulterada, recusas de proveniência/revisão | `tests/modules/test_modules.py` | Nenhum teste contra dados, rede, pacman ou dispositivos reais; `lab up --apply` nunca executado; analisadores só em formatos básicos; sem front end | Alta |
| IA futura (NIGHTMARE AI) | Só status | n/a | `ai-future/README.md` PLANNED / NOT INSTALLED | Teste de coerência | Nada instalado, de propósito (fase 2) | Fase 2 |

## Defeitos encontrados e corrigidos durante o desenvolvimento

1. Códigos de recuperação com zero à esquerda eram rejeitados pelo módulo PAM real (lidos como octal). Achado por teste intermitente; corrigido e coberto por teste.
2. `chgrp` resolvia nomes de grupo no sistema hospedeiro em vez da raiz alvo; passou a usar GID numérico.
3. O pytest ignorava `tests/build` silenciosamente; corrigido em `pytest.ini`.
4. O validador acusava o hash do modo individual; passou a usar `build-info.json` como fonte de verdade.
5. Linhas do banner passavam de 80 colunas; agora quebram.
6. A marca inicial lembrava um logotipo conhecido e o corte laranja vazava; redesenhada (lua e corte).
7. Elementos do tema GRUB desalinhavam em telas 4:3; passaram a ser componentes posicionados relativamente.

## Revisão independente (agente separado, 2026-12-22)

Contagens refeitas pelo revisor: 307 testes rápidos e 14 scripts no shellcheck, iguais ao relatório. Achados e destino:

* `SUDO_UID` podia ser forjado com `sudo env SUDO_UID=0 ...`: **corrigido** (o UID de login do kernel vence; teste adicionado).
* `audit export` seguia links simbólicos e tinha janela de permissão: **corrigido** (`O_EXCL|O_NOFOLLOW`, modo 0600 na criação; teste adicionado).
* A palavra minúscula "legion" existe na imagem de produção, nas listas de palavras proibidas de senha. É intencional (rejeita a senha pública conhecida) e nenhuma conta, hash ou texto de boas-vindas de produção a usa; os testes de produção procuram "Legion" com maiúscula nos arquivos. Decisão do dono: manter ou remover.
* `admin` é equivalente a root por sudo (decisão de projeto): a trilha de auditoria e o MFA do console não impedem quem tem sudo de usar `useradd` direto. Aberto, documentado em `docs/SECURITY-MODEL.md`.
* A cadeia de auditoria não tem chave: detecta edição por quem não é root; contra root só vale com âncora guardada fora da máquina. Aberto.
* No modo production/individual, repor a mesma senha temporária com novo sal só é barrado pelo `pam_pwquality` (difok). Aberto, baixa prioridade.
* Linha 6 e 11 dependem dos 2 testes QEMU, que não rodam no conjunto rápido; o revisor não os executou (executados por mim).

## Defeitos e riscos abertos

* Nenhuma ISO real; todo o caminho `mkarchiso` é não testado.
* Ordem do hook `plymouth` no initramfs, tamanho da imagem fallback e compatibilidade com Ventoy: não verificados.
* Dependência de uma fonte cuja licença declarada diverge do upstream (L-3).
* A licença do projeto (GPL-3.0-or-later) é proposta, aguarda confirmação do dono.

## Próximas ações

1. Rodar `scripts/build.sh` em uma máquina Arch (ou o workflow `build-iso`) e anexar o log e o relatório de pacotes.
2. Corrigir o que o primeiro build real revelar; só então atualizar as notas "Não avaliado".
3. Boot da ISO em VM com KVM: kernel, Plymouth, login, troca de senha do `Secret`, MFA.
4. Resolver L-1 a L-3.

## Addendum 0.5.0-dev: Plasma layer

| Funcionalidade | Existência | Qualidade | Evidência | Teste executado | Problemas | Prioridade |
| --- | --- | --- | --- | --- | --- | --- |
| Tier desktop-plasma | Existe | Não verificada | packages/tiers/desktop-plasma.txt; manifest com evidência "unverified" | Teste de consistência (texto) | Nomes de pacote de memória; tamanho não medido | Alta |
| Look-and-Feel, layout, SDDM | Existe | Não verificada | desktop/airootfs | Presença e conteúdo como texto | Nunca carregado por Plasma/Qt; sintaxe QML/JS não validada | Alta |
| Esquema de cores, Konsole, wallpaper | Existe | Boa na checagem de paleta e contraste | branding/src/plasma.py | Paleta, contraste 4.5, wallpaper sem azul/roxo | Aparência real não vista | Média |
| Aviso dev no login | Existe | Boa | assembler | Dev tem aviso; produção não | Exibição real não vista | Média |
