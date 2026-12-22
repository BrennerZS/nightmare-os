# Auditoria inicial do ambiente (2026-12-19, atualizada em 2026-12-22)

Esta auditoria descreve o ambiente onde a fundação foi escrita e testada. Ela responde à exigência do briefing de analisar o ambiente antes de implementar.

## Ambiente de desenvolvimento (sandbox)

| Item | Valor observado |
| --- | --- |
| Sistema | Ubuntu 24.04.5 dentro de uma microVM Firecracker, kernel 6.18.44 |
| Recursos | 2 CPUs, 7,8 GiB de RAM, cerca de 60 GB de disco, usuário root |
| Linguagens | Python 3.13, Bash, git 2.43 |
| Virtualização | QEMU 8 com OVMF; **sem /dev/kvm**, portanto só emulação por software (lenta) |
| Ferramentas de ISO presentes | xorriso, mksquashfs, grub-mkrescue/grub-mkfont/grub-script-check, shellcheck |
| Ferramentas de teste presentes | pamtester, pam_google_authenticator, nft, visudo, cryptsetup, openssl, Playwright/Chromium |
| Ausentes | pacman, mkarchiso, pacstrap, daemon Docker |
| Rede | Saída HTTPS por proxy com lista de permissão: pip e npm funcionam; **mirrors do Arch, mirrors do BlackArch, Docker Hub, ghcr.io e downloads de releases do GitHub retornam 403** |

Consequência direta: **a ISO real não pode ser construída nesse ambiente.** Tudo que depende de `pacman`/`mkarchiso` foi escrito, revisado contra o código-fonte do archiso e testado com substitutos (fakes), nunca contra os repositórios reais.

## Repositório

O repositório foi criado vazio em `/home/claude/nightmare-os` e tem histórico git próprio. Nenhum arquivo, configuração ou script de outro projeto foi encontrado na máquina nem copiado. `scripts/check-independence.sh` verifica isso automaticamente (ver `docs/INDEPENDENCE.md`).

## Fontes consultadas (somente leitura, tratadas como dados não confiáveis)

* archiso, tag v92: formato do perfil, modos de boot, regras do mkarchiso, perfil releng.
* BlackArch: repositório de PKGBUILDs (commit f29fceb, 2026-12-18), blackarch-iso, blackarch-site (strap.sh, fingerprints dos assinantes).

## Limites conhecidos desta auditoria

* Tamanhos publicados das ISOs do BlackArch vêm de uma página em cache de 2023 e não foram confirmados hoje.
* Versões de pacotes do Arch e do BlackArch não puderam ser consultadas; por isso 29 das 63 ferramentas do manifesto estão marcadas "não verificado".
