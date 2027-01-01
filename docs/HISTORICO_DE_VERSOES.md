# Nightmare OS: apresentação e histórico por versão

Última atualização: 2026-12-30 (v0.11, branch `sovereign`).
Regra do documento: só consta como "funciona" o que foi comprovado por teste ou log. O resto está marcado como não testado ou não verificado.
Manutenção: a cada versão nova este arquivo é atualizado (nova seção de versão, resumo e lista "O que falta").

---

## Apresentação

**Nightmare OS** ("Advanced Operations Platform") é uma distribuição Linux independente, construída do zero sobre Arch Linux e o ecossistema oficial do BlackArch, gerada com Archiso em formato LiveBoot.

- **Identidade:** preto, branco, vermelho e laranja (#050505, #101010, #F5F5F5, #A6A6A6, #E32636, #9F1423, #FF781F, #D95716). Lema: "BUILD FROM ZERO. ENGINEER EVERYTHING."
- **Desktop:** KDE Plasma dos pacotes do Arch com camada visual própria (tema, cores, papel de parede, login SDDM, launcher próprio). Não é um fork do código do Plasma.
- **Regras de segurança do projeto:** sem backdoors nem contas ocultas; edição dev traz a conta pública temporária `Secret`/`Legion`, com troca recomendada mas não obrigatória (decisão do dono) e nunca para uso remoto; ferramentas ofensivas só para laboratório próprio ou avaliação autorizada; nunca altera o disco nem o bootloader do Windows automaticamente.
- **Limite:** ISO de no máximo 5.000.000.000 bytes (ficou em 4 GB de 2026-12-27 a 2026-12-29); o build falha se passar.
- **Edições previstas:** CORE, DEVELOPER, SECURITY, ENTERPRISE. Só a edição dev foi construída.
- **Repositório:** `BrennerZS/nightmare-os`, branch de trabalho `sovereign`.

### Estado atual em uma tabela

| Item | Situação | Evidência |
|---|---|---|
| ISO gera e passa na checagem estrutural | Funciona | Builds de CI com sucesso, `verify-iso.sh` passou |
| Tamanho | 2,26 GB de 5 GB | Release `iso-dev-51748611724`: partes de 1.992.294.400 e 265.682.944 bytes |
| Menu GRUB (UEFI) | Funciona | Teste em QEMU com captura e OCR |
| Kernel, archiso e systemd até o login em texto | Funciona | Log serial do teste de boot |
| Login SDDM com tema Nightmare | Carrega sem erro de QML | Log do teste de boot nº 8 |
| Desktop Plasma depois do login | NÃO verificado | Nenhum teste chegou até lá |
| Aparência real da tela | NÃO verificada | Só números (brilho, nº de cores) |
| Autoboot do menu BIOS | NÃO resolvido | Menu aparece no serial, sem autoboot na janela do teste |
| Instalador | Parcial, não testado | Abre o `archinstall` com confirmação; não copia a camada Nightmare |
| Edição de produção | Nunca gerada | Só a dev foi construída |
| Launcher próprio (plasmoid) | QML nunca validado | Só os 14 testes Python do indexador passam |

---

## v0.1: Fundação

- Estrutura do repositório, perfil Archiso, camadas (core, identity, modules, shell, security, development), tiers de pacotes, manifesto, gates de tamanho, documentos, testes.
- Interface HTML/CSS/JS de pré-visualização (console e desktop).
- **Acertos:** base reproduzível e testada em Python; gate de 5 GB que derruba o build.
- **Problemas:** nomes de pacote escritos de memória, sem checagem contra o repositório.

## v0.2: Project Sovereign

- Edições, Owner Console, identidade (papéis OWNER/ADMIN/OPERATOR/ANALYST/AUDITOR/USER/PENDING), módulos, IA como componente controlado, documentos exigidos.
- Decisão do dono: usar KDE Plasma modificado (ADR 0005): pacotes do Arch mais camada de tema própria, sem fork.
- **Acertos:** documentação e regras de segurança registradas e cobertas por testes.
- **Problemas:** nenhum build real ainda; tudo validado só por testes locais.

## v0.3: Desktop Plasma e visual

- Tier `desktop-plasma`, Look-and-Feel `org.nightmare.desktop`, esquema de cores, perfil do Konsole, papel de parede, tema SDDM, extras (spectacle, ark, kate, gwenview, plasma-systemmonitor, kdeplasma-addons, kvantum, okular).
- **Erros e correções do primeiro build:**

| Erro | Causa | Correção |
|---|---|---|
| `unknown tier(s): desktop-plasma` | Workflow rodou na `main`, que não tem o tier | Rodar na `sovereign` |
| Keyring BlackArch: PGP inválido | Chave não confiada no pacman | Primeiro `SigLevel=Never` (descartado); depois o `setup-blackarch-host.sh` do `main`, que verifica o assinante fixo e o marca como confiável |
| Permissões e symlink perdidos | Upload pela web removeu bits de execução e trocou o symlink `localtime` por cópia | Restaurados a partir da `sovereign` |
| `qt5-wayland` indisponível | Pacote fora do tier correto | Removido do tier e do manifesto |

## v0.4: CI estável, Command Seal e release em partes

- Pacote "Command Seal" do Hermes integrado: papel de parede institucional com selo de cinco pontas, laranja removido do esquema de cores do KDE, painel fixo, animações do KWin reduzidas, cartão de login "identificação do operador".
- **Erros e correções:**

| Erro | Causa | Correção |
|---|---|---|
| Testes falhando no runner | Precisavam de root (`useradd --root`, PAM, `nft -c`) | CI roda `sudo -E env "PATH=$PATH" make test-fast` |
| Teste de branding instável | Comparava bytes de PNG, que variam com Pillow/zlib | Comparação por pixels |
| YAML quebrado | Nome de passo com dois-pontos | Nome corrigido |
| Disco cheio no runner | Imagem grande | Limpeza no início do job (commit do dono) |
| Upload do artefato falhou | Cota do Actions esgotada | Opção `release`: ISO dividida em partes de 1900 MB num prerelease |
| Falha ao gravar `build/release` | Diretório do root | Uso de `$RUNNER_TEMP/release` |
| Commit/push com teste falhando | Eu encadeei commit e push sem condicionar ao teste | Corrigido no commit seguinte; regra: só commitar com testes verdes |

- **Resultado:** builds `51661190716` e `51665905626` com sucesso, ISO de 2,09 GiB (2.243.493.888 bytes), 151 pacotes encontrados, checagem estrutural aprovada.

## v0.5: Boot, menus, launcher e instalador (marco atual)

**Motivo:** o dono relatou que a ISO "não liga". Criei o workflow `boot-test.yml`, que sobe a ISO em QEMU (UEFI, BIOS e kernel direto) e imprime tudo no log.

**Investigação do boot:**

| Rodada | O que mostrou | O que fiz |
|---|---|---|
| 1 a 3 | Catálogo El Torito correto, volume `NIGHTMARE_202612`; GRUB UEFI renderiza e inicia; kernel e systemd chegam ao login em texto; resto da tela preta | Ajustes no teste (diretório de instalação é `/nightmare`, não `/arch`; códigos de saída; log completo) |
| 4 | Xorg, kwin_wayland, plasmashell, SDDM presentes; `sddm-helper exited with 127` | Pacotes explícitos: Xorg, Mesa, runtime Qt6, ferramentas de VM |
| 5 | Ainda 127 com greeter X11 | Greeter passou a rodar no KWin (Wayland) |
| 6 | **Causa raiz:** `/usr/bin/sddm-greeter` exigia `libQt5Quick.so.5`, ausente | `image-finalize` aponta `/usr/bin/sddm-greeter` para `sddm-greeter-qt6` |
| 7 | Greeter Qt6 roda, mas o tema caía no padrão: `Main.qml:72: Cannot assign to non-existent property "currentIndex"` | `import SddmComponents` (sem uso) escondia o ComboBox; removido e coberto por teste de regressão |
| 8 | Tema Nightmare carrega sem erro; aos 300 s a tela tinha 425 cores a 1280x800 | Nenhuma correção pendente conhecida nessa etapa |

**Outros itens entregues nesta versão:**
- Menus GRUB e syslinux reescritos: Live pt-BR (padrão), Live inglês, Instalar (marcado "em desenvolvimento"), Gráficos seguros (`nomodeset`), Recuperação, Memtest, firmware UEFI, Reiniciar, Desligar, com atalhos e rodapé de ajuda.
- Launcher próprio: `nightmare-apps` (indexador de apps, grupos, busca, lançamento sem shell, ações de sessão fixas) e plasmoid `org.nightmare.launcher`; script `nightmare-desktop-safe`.
- `nightmare-install`: pede a palavra `INSTALAR` e então abre o `archinstall`; nunca particiona sozinho nem mexe no boot do Windows.
- Pacote `plasma-x11-session` removido (não existe nos repositórios).
- Documento `docs/PLASMA.md` com os achados do boot.

**Resultado:** build `51748611724` com sucesso, ISO de 2,26 GB, 420 testes locais passando. O workflow de teste de boot ainda termina como falha; a causa provável é o tempo limite do BIOS/UEFI no QEMU lento, não confirmada.

**Lições:**
1. Nome de pacote escrito de memória precisa ser conferido (`verify-packages.sh`).
2. O teste de boot em CI achou a causa raiz; sem ele eu estaria chutando.
3. Testes que passam não provam que o desktop aparece; só um boot real prova.
4. Commit e push só depois de testes verdes.

## v0.5.1: conta Secret sempre disponível (decisão do dono)

- **Relato:** o login com `Secret` / `Legion`, digitado corretamente, foi recusado.
- **Hipótese (não confirmada em boot real):** a conta era criada com a senha expirada (`lastchg=0`) para forçar a troca; o console de texto pede a troca, mas a tela gráfica (SDDM) não sabe pedir e rejeita o login.
- **Decisão do dono:** a conta deve estar sempre disponível, com recomendação de troca, sem obrigatoriedade ("liberdade").
- **O que mudou (edição dev):** senha sem expiração; a conta nasce no grupo `nm-admin` (administradora, com `sudo` por senha); aviso no login gráfico e no terminal passou de "obrigatório" para "recomendado". Testes ajustados; 420 passam.
- **Mantido:** login remoto continua negado (`DenyUsers Secret`, `sshd` desativado na imagem), por ser senha pública; a edição de produção continua sem credenciais padrão.
- **Risco aceito pelo dono:** qualquer pessoa com acesso físico ou à sessão Live pode entrar como administrador. É coerente com uma imagem de testes, não com um sistema instalado em uso real; a recomendação de troca fica visível.
- **Pendente:** confirmar o login em boot real (o teste de boot em CI ainda não faz login).

## v0.6: Arsenal de ferramentas, visual com o emblema, Owner Console e Configurações

- **Catálogo real:** 4.827 entradas do BlackArch geradas dos PKGBUILD oficiais (commit e data gravados no JSON): 3.567 ok, 1.161 dependem de Python 2 (não instaladas), 99 quebradas segundo os mantenedores. Kali: 778 nomes extraídos da página oficial (completude estimada em cerca de 95%; pacotes e contagem de comandos incompletos). 436 nomes coincidem; o resto do Kali fica marcado `kali-only`, porque não se mistura APT com pacman.
- **Security Arsenal / Store:** `nightmare-store` (busca, categorias, 52 coleções por grupo do BlackArch, plano, instalação com confirmação `INSTALAR`, histórico). 8 testes. Nunca executado contra o repositório BlackArch real. Interface gráfica, Flatpak, AUR e AppImage: planejados. Play Store: não distribuível pelo projeto; só seria possível via contêiner Android instalado pelo próprio usuário (não implementado).
- **Visual:** a lua foi removida de todas as artes. O emblema enviado pelo dono virou: animação do Plymouth (emblema surge do escuro, halo vermelho pulsa, olhos acendem com tremulação, brasas, barra de progresso; 288 KB, verificada só de forma estática e por prévias em `docs/evidence/boot-anim-*.png`), fundo do GRUB e do syslinux, login SDDM e papel de parede.
- **Owner Console:** a lista de usuários não carrega tudo de uma vez. No painel web, cada usuário é uma linha recolhida que só mostra detalhes ao abrir (busca e "mostrar mais" de 20 em 20). Na linha de comando, `users list` é paginado e há `users show`. O atalho do desktop passou a usar `sudo`, porque os comandos de administração exigem root. Textos desatualizados do painel (ISO "nunca gerada", troca de senha obrigatória) foram corrigidos.
- **Central de Configurações:** `nightmare-settings` lê o estado real em 13 páginas (sistema, dispositivos, rede, personalização, aplicativos, contas, segurança, armazenamento, energia, acessibilidade, data e hora, idioma, atualizações), com visão web local (apenas 127.0.0.1, token por execução, somente leitura). Altera apenas fuso, hostname e teclado do console, com confirmação. 5 testes. A interface gráfica nativa e as demais alterações continuam planejadas.
- **ISO em arquivo único (pedido do dono):** o release passa a publicar a ISO inteira quando ela tem menos de 2 GiB (limite do GitHub por arquivo). Para isso foram retirados do tier do desktop Kate, Gwenview, Okular, KDE Plasma addons, Kvantum e vulkan-swrast (instaláveis sob demanda). Se a ISO continuar acima do limite, o workflow volta a dividir em partes; o tamanho final só é conhecido depois do build.
- **Decisão registrada do dono:** atualizações de segurança publicadas pelo painel, opcionais mas recomendadas; chave de assinatura do projeto fora do painel, de IAs e de conectores. Ainda não implementado.
- **Não feito (pedido, mas fora do alcance desta versão):** aplicativo Android NETFORGE MOBILE (o dono pediu usar só a ideia), módulos AEGIS completos (localização, industrial, governo), loja gráfica, compositor próprio, todos os aplicativos nativos da lista. Nada disso existe.

---

## v0.7 (em andamento, 2026-12-26)

- IMPLEMENTADO e testado: loja grafica (`nightmare-store gui`) com Ferramentas, Colecoes, GitHub, Sobre e painel Plano; nunca instala sozinha (abre o terminal, onde ficam a confirmacao INSTALAR e a senha do sudo). Teste em navegador real com capturas em `docs/evidence/store-*.png`.
- IMPLEMENTADO e testado: busca e clone de repositorios publicos do GitHub (clone raso, confirmacao CLONAR, nada e compilado). Consulta real ao GitHub NAO testada (so resposta simulada).
- PARCIAL, nao verificado em boot real: drivers de video no initramfs contra o piscar do boot.
- Navegador Falkon e apps Gwenview, Kate, Okular de volta; ClamAV, Valgrind e firmware Marvell saem da ISO (sob demanda) para caber em arquivo unico. Tamanho final: so apos o build.
- DECISAO: nao criamos menu de ferramentas ofensivas com execucao sem senha e sem root, nem senha de root. Ferramentas instalam pela loja; uso com sudo e a senha da conta.
- Teste instavel observado uma vez: `test_files_create_rename_delete_and_editor` falhou na suite completa e passou isolado (2 de 2); causa nao investigada.

### v0.7, parte 2 (2026-12-27)

- IMPLEMENTADO e testado: Nightmare ID por conta (NM-XXXX-XXXX-XXXX, aleatorio, nunca reutilizado), exibido em `users list/show`, busca por `users find-id`, criado na criacao da conta e no boot (`nightmare-ids.service`). O e-mail `nome@nightmare.local` e so uma identidade planejada: NAO existe servico de e-mail.
- IMPLEMENTADO e testado (nao verificado no Plasma real): redesenho "Nightmare Glass" (barra flutuante de vidro centralizada, menu estilo Windows 11, ilha de bandeja, tema de desktop). Capturas em `docs/evidence/glass-*.png` sao MOCKUPS em HTML, nao o desktop real.
- IMPLEMENTADO e testado: Tour do Nightmare OS dentro da ISO, narrado em texto pelo Night (abre no primeiro login e pelo menu). Voz: o roteiro foi enviado ao ElevenLabs, mas nao consegui baixar os audios para a ISO nem para o video (PLANEJADO). O video `Tour Nightmare OS.mp4` e mudo, com legendas.
- Loja: instalacao pela tela com pkexec, clone automatico, releases e pacotes do Kali isolados (ver docs/STORE.md). Nada disso foi testado com pacman, GitHub ou Kali reais.

### v0.7, parte 3 (2026-12-27): Night e Owner Console visual

- Night, assistente offline: busca BM25 sobre a documentação e notas ensinadas, com fontes e confiança; janela de conversa e terminal. IMPLEMENTED (testes automatizados). Não é um modelo treinado; gancho opcional para Ollama local, testado só com simulação.
- Owner Console visual: `sudo nightmare-owner gui`, somente leitura, autorização real (papel e MFA) no terminal. IMPLEMENTED (teste automatizado). Senha fixa pedida pelo dono NÃO foi implementada: um portão de senha em página web seria falso.
- Verificação: suíte completa 508 passed; lint ok. Nada disto foi testado em boot real.

### v0.7, parte 4 (2026-12-27): tour narrado

- Tour com 11 slides (inclui o Night), com capturas renderizadas da loja, do Night, do Owner Console (dados de exemplo), do menu de boot e do splash; o desktop continua sendo mockup e está rotulado.
- Vídeo narrado com a voz offline RHVoice Leticia-F123 (sintética). O áudio do ElevenLabs não pôde ser baixado neste ambiente; `render_tour_video.py --voice-dir` aceita as gravações.
- Observado no render do GRUB em 800x600: o texto da contagem regressiva é cortado à direita. Ainda não corrigido.

### v0.8 (2026-12-27): edição geral

- Ajustes para Wi-Fi e apps que não abriam (causas prováveis, sem confirmação em aparelho real): cow_spacesize=4G, xdg-utils, firmware Marvell e Broadcom, NetworkManager, KWallet.
- Firefox como segundo navegador e padrão; wallpapers Brasas e Horizonte; login com visual novo.
- Login com e-mail local ou Nightmare ID (QML testado com PySide6, sem SDDM/PAM reais).
- Ferramentas de segurança sob solicitação via WhatsApp com código assinado. Faltam o número e a chave pública do dono.
- Android/Play Store sob demanda via Waydroid. Não testado.
- CI: dependência numpy adicionada.
- Teto da ISO reduzido de 5 GB para 4 GB por decisão do dono. A ISO `iso-dev-52174162376` (2.139.127.808 bytes) já cumpre.
- Erro: a primeira build da v0.8 falhou porque o pacote `broadcom-wl` não existe nos repositórios configurados. Removido; chips Broadcom usam os drivers do kernel com o `linux-firmware`, e placas que só funcionam com o driver proprietário ficam sem Wi-Fi.
- Erro: a CI falhava porque o gerador da base de conhecimento lia a pasta oculta `.pytest_cache` e o teste do branding comparava o PNG embutido no SVG byte a byte. Corrigidos.

### v0.9 (2026-12-28): apps nativos e boot mais rápido

- Painel do Dono, Loja, Arsenal, Configurações e Night abrem em janela própria com menu (PySide6), sem servidor localhost. Janelas do Painel e do Arsenal testadas fora de uma máquina real.
- Arsenal: catálogo BlackArch e Kali protegido por senha (só o hash vai na imagem). As ferramentas não vêm instaladas: não cabem na ISO e são instaladas sob demanda.
- Conta de dono: criada no próprio aparelho, pela janela do Painel; a imagem não leva conta nem senha de dono. Login também por e-mail.
- Boot: menu de 15/20 s para 3 s, sistema compactado com zstd (abre mais rápido, ISO maior), indexação de arquivos desligada. Tempo de boot ainda a medir.
- Catálogo: entradas inválidas removidas.

### v0.10 (2026-12-28): menu de boot sem cronômetro e ferramentas pré-instaladas

- Menu de boot (UEFI e BIOS) espera a escolha, sem contagem regressiva.
- A ISO passa a trazer o pacote security-core (nmap, tshark, sqlmap, john, hydra, aircrack-ng e outras), com atalhos no menu que abrem a ajuda de cada ferramenta, sem administrador. As pesadas e o resto do catálogo continuam sob demanda.
- ISO dividida em 2 partes: o release leva scripts para juntar. Gravar só a primeira parte não funciona.
- Teste de boot ampliado: aceleração KVM, gráficos seguros, pendrive em UEFI e capturas de tela.

### v0.11 (2026-12-30): jogos, apps do dia a dia e visual novo

- Steam, Lutris, Wine, GameMode, MangoHud e drivers Vulkan AMD/Intel. ISO `iso-dev-52508840396`: 4.376.662.016 bytes, em 3 partes. Nenhum jogo foi testado; jogos com anti-cheat podem não rodar e o driver proprietário da NVIDIA não está incluído.
- Apps e ferramentas de desenvolvimento: KDE Connect, Bluetooth, gerenciador de partições, Rust, PHP, Podman, OpenJDK.
- Ferramentas de segurança só aparecem no menu depois da liberação ("Ativar acesso"). É organização de menu, não barreira: pelo terminal com sudo elas continuam rodando.
- Visual novo no menu de boot, no login (brasas e borda animadas) e na área de trabalho. Conferido por imagens geradas fora da ISO.
- zram e "Modo Desempenho" (desliga animações e desfoque). Ganho de desempenho não medido.
- "Gráficos seguros" corrigido em BIOS e UEFI; atalho do ExifTool corrigido.
- Três papéis de parede com personagens originais (gerados por IA no Canva) em rotação na área de trabalho, na tela de bloqueio e no login com zoom e transição. Efeitos de janela gelatinosa e lâmpada mágica, desligáveis no Modo Desempenho.

### v0.12 (2026-12-31): persistência, visual de jogo e vídeo

- Opção "Live com persistência" no menu de boot e app "Persistência". Teste em máquina virtual: num disco virtual de 129 GB (120 GiB) sobraram 120 GB livres (112 GiB) e um arquivo salvo continuou lá depois de reiniciar. Para ter isso de verdade, pendrive ou SSD de 256 GB; num de 128 GB sobram cerca de 110 GB (estimativa). Pendrive real e Ventoy não testados. Sem criptografia.
- Login com moldura de HUD, tela de abertura com barra de carregamento (ainda não vista em captura) e ícones próprios da Loja e do Painel do Dono.
- Correções: a tecla Windows abre o menu; a Loja e o Painel do Dono não somem mais quando o arsenal está oculto. Conferido nas capturas da ISO nova.
- ISO `iso-dev-52950116320`: 4.380.919.808 bytes, em 3 partes. 76 itens de menu conferidos, 0 problemas.
- Vídeo novo de 48 s com duas vozes em português (síntese local) e trilha própria.

### v0.13 (2027-01-01): persistência não trava mais

- Sem a partição `NIGHTMARE_DATA`, a opção de persistência avisa e liga sem salvar, no lugar de cair num console de emergência (menu UEFI; no menu BIOS continua como antes).
- Conferido só por testes de arquivo. Boot ainda não testado.

## O que falta

1. Testar em computador e pendrive reais (boot, Wi-Fi, vídeo, persistência).
2. Testar jogos; o driver proprietário da NVIDIA não está incluído.
3. Instalador de verdade, que copie a camada Nightmare para o disco.
4. Construir e testar a edição de produção.
5. Painel do dono publicando atualizações de segurança assinadas.
6. Número de WhatsApp e chave pública do dono para os códigos de acesso.
