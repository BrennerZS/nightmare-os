# Nightmare OS: histórico de versões, erros e acertos

Documento gerado em 2026-12-25. Cobre o trabalho na branch `sovereign` até o commit `273c7c8`.
Regra deste documento: só consta como "funciona" o que foi comprovado por teste ou log. O resto está marcado como não testado.

## 1. Resumo rápido

| Item | Situação | Evidência |
|---|---|---|
| ISO gera e passa na checagem estrutural | Funciona | Builds de CI com sucesso, `verify-iso.sh` passou |
| Tamanho da ISO | 2,26 GB, limite 5 GB | Release `iso-dev-51748611724`: partes de 1.992.294.400 e 265.682.944 bytes |
| Menu GRUB (UEFI) aparece | Funciona | Teste em QEMU com captura de tela e OCR |
| Kernel, archiso e systemd chegam ao login em texto | Funciona | Log serial do teste de boot |
| Tela de login SDDM com tema Nightmare | Carrega sem erro de QML | Log do teste de boot nº 4 |
| Desktop Plasma depois do login | NÃO verificado | Nenhum teste chegou até lá |
| Aparência real (imagem) da tela | NÃO verificada | Só números (brilho, nº de cores) |
| Menu BIOS (syslinux) escolher e iniciar sozinho | NÃO resolvido | Menu aparece no serial, mas não houve autoboot dentro da janela |
| Instalador | Parcial, não testado | Só abre o `archinstall` com confirmação; não copia a camada Nightmare |
| Edição de produção | Nunca foi gerada | Só a edição dev foi construída |
| Launcher próprio (plasmoid) | Código escrito, QML nunca validado | Só os testes em Python do indexador passam |

## 2. Linha do tempo das versões

### Fase 1: base do projeto (antes da fase Sovereign)
- Estrutura do repositório, perfil Archiso, camadas (core, identity, modules, shell, security, development), tiers de pacotes, manifesto, gates de tamanho (falha acima de 5 GB), documentos e testes.
- Interface em HTML/CSS/JS (console e desktop de pré-visualização).

### Fase 2: Project Sovereign
- Edições, Owner Console, identidade, módulos, IA como componente controlado, documentos exigidos.
- Pedido do dono: usar KDE Plasma modificado. Decisão registrada na ADR 0005: Plasma dos pacotes do Arch mais uma camada própria de tema (Look-and-Feel `org.nightmare.desktop`, esquema de cores, perfil do Konsole, papel de parede, tema do SDDM). Não houve fork do código-fonte do Plasma.

### Fase 3: visual e Command Seal
- Extras de desktop: spectacle, ark, kate, gwenview, plasma-systemmonitor, kdeplasma-addons, kvantum, okular.
- Pacote "Command Seal" do Hermes (outra IA) integrado: papel de parede institucional com selo de cinco pontas, laranja removido do esquema de cores do KDE, painel fixo, animações do KWin reduzidas, cartão de login "identificação do operador".

### Fase 4: CI e builds (cronologia dos erros)

| # | Erro | Causa | Correção |
|---|---|---|---|
| 1 | `unknown tier(s): desktop-plasma` | Workflow rodou na `main`, que não tinha o tier | Rodar na branch `sovereign` |
| 2 | Keyring BlackArch: `invalid or corrupted package (PGP signature)` | Chave do BlackArch não confiada no pacman | Primeiro um workaround com `SigLevel=Never` (descartado); depois o script `setup-blackarch-host.sh` do `main`, que verifica o assinante fixo e o marca como confiável |
| 3 | Conflitos de merge e permissões perdidas | Uploads pela web removeram bits de execução e trocaram o symlink `localtime` por cópia | Restaurei permissões e symlink a partir da `sovereign` |
| 4 | Testes falhando no runner | Testes precisavam de root (`useradd --root`, PAM, `nft -c`) | CI passou a rodar `sudo -E env "PATH=$PATH" make test-fast` |
| 5 | Teste de imagem do branding instável | Comparava bytes de PNG, que variam com Pillow/zlib | Comparação por pixels decodificados |
| 6 | YAML quebrado | Nome de passo com dois-pontos | Nome corrigido |
| 7 | Disco cheio no runner | Imagem grande | Limpeza de disco no início do job (commit do dono) |
| 8 | Falha no upload do artefato | Cota de armazenamento do Actions esgotada | Opção `release`: divide a ISO em partes de 1900 MB num prerelease |
| 9 | Falha ao gravar `build/release` | Diretório pertencia ao root | Usar `$RUNNER_TEMP/release` |
| 10 | Commit/push feito com teste falhando | Eu encadeei commit e push sem condicionar ao resultado dos testes | Corrigido no commit seguinte. Regra adotada: só commitar com testes passando |
| 11 | `plasma-x11-session` não existe nos repositórios | Nome de pacote escrito de memória | Removido do tier e do manifesto |

Builds bem-sucedidos de referência: `51661190716`, `51665905626` (2,09 GiB) e `51748611724` (a atual).

### Fase 5: "a ISO não liga" (investigação de boot)

Criei o workflow `boot-test.yml`, que sobe a ISO em QEMU (UEFI, BIOS e boot direto do kernel) e imprime tudo no log. Rodadas e achados:

| Teste | O que mostrou | O que fiz |
|---|---|---|
| 1 a 3 | Catálogo El Torito correto, volume `NIGHTMARE_202612`. Menu GRUB UEFI renderiza e inicia. Kernel e systemd chegam ao login em texto. Tela preta no resto | Ajustes no próprio teste (diretório de instalação é `/nightmare`, não `/arch`; códigos de saída; log completo) |
| 4 (inspeção da imagem) | Xorg, kwin_wayland, plasmashell e SDDM presentes. `sddm-helper exited with 127`: o greeter morria na hora | Pacotes explícitos (Xorg, Mesa, runtime Qt6, ferramentas de VM) |
| 5 | Ainda 127 com greeter X11 | Troquei o greeter para KWin (Wayland) |
| 6 | **Causa raiz:** `/usr/bin/sddm-greeter: error while loading shared libraries: libQt5Quick.so.5` | O hook `image-finalize` agora aponta `/usr/bin/sddm-greeter` para `sddm-greeter-qt6` |
| 7 | Greeter Qt6 roda, mas o tema caía no padrão: `Main.qml:72: Cannot assign to non-existent property "currentIndex"` | `import SddmComponents` (sem uso) escondia o ComboBox do QtQuick.Controls. Removi o import e adicionei teste de regressão |
| 8 (última) | Tema Nightmare carrega sem erro. Aos 300 s a tela tinha 425 cores a 1280x800 | Sem correção pendente conhecida nessa etapa |

O workflow de teste ainda termina como falha. A causa provável é o limite de tempo do BIOS/UEFI no QEMU lento, mas isso não foi confirmado.

## 3. Menus de boot (GRUB e syslinux)

Reescritos nesta sessão. Entradas: Live pt-BR (padrão), Live inglês, Instalar (marcada "em desenvolvimento"), Gráficos seguros (`nomodeset`), Recuperação (console de texto), Memtest, firmware UEFI, Reiniciar, Desligar. Cada uma com atalho de teclado, tempo de 15 s no GRUB e rodapé explicando as teclas. Testes automáticos do GRUB passam; a aparência no hardware real não foi vista.

## 4. Desktop próprio

- Escrito e testado em Python (14 testes): indexador de aplicativos (`nightmare-apps`), grupos, busca, lançamento sem shell, ações de sessão fixas.
- Escrito, nunca validado: plasmoid `org.nightmare.launcher` (QML), script `nightmare-desktop-safe`.
- Decisão consciente: barra de tarefas continua a `icontasks` original do Plasma, e não há tema de desktop Plasma próprio além do Look-and-Feel. Motivo: APIs que não consigo testar aqui.

## 5. Lições aprendidas

1. Nomes de pacote escritos de memória precisam ser checados contra o repositório (`verify-packages.sh`).
2. Teste de boot em CI foi o que achou a causa raiz. Sem ele, eu teria continuado chutando.
3. Testes que passam não provam que o desktop aparece. Só um boot real prova.
4. Commit e push só depois de testes verdes.

## 6. O que falta

- Confirmar o desktop Plasma depois do login (ideia: capturar a tela e salvar como evidência legível).
- Checar sintaxe do QML do plasmoid e do SDDM no CI (`qmllint`).
- Resolver o autoboot do menu BIOS.
- Instalador de verdade (copiar a camada Nightmare para o disco).
- Construir e testar a edição de produção.
- Testar em hardware real e em VirtualBox/VMware.
