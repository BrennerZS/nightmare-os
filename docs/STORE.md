# Nightmare Store e Security Arsenal

Estado em 2026-12-26. Classificação: IMPLEMENTED = existe e tem teste automático; PARTIAL = existe, sem teste em boot real; PLANNED = não existe.

## O que existe

| Recurso | Estado | Observação |
|---|---|---|
| Catálogo BlackArch (4.827 entradas) | IMPLEMENTED | Gerado dos PKGBUILD e das listas do mantenedor (commit registrado no JSON) por `scripts/gen_blackarch_catalog.py` |
| Catálogo Kali (778 nomes) | PARTIAL | Nomes da página oficial; pacotes e contagem de comandos incompletos; completude dos nomes estimada em cerca de 95% |
| Mapeamento Kali para BlackArch/Arch | IMPLEMENTED | Por nome idêntico: 436 em comum. Ferramentas só do Kali ficam marcadas `kali-only` e não são instaláveis |
| Busca, categorias, coleções, filtros | IMPLEMENTED | `nightmare-store search/info/categories/collections/stats` |
| Plano e instalação com confirmação | IMPLEMENTED | `plan` só descreve; `install` pede digitar `INSTALAR` e usa `pacman -S --needed`; planos acima de 300 pacotes exigem `--allow-large`; histórico em `~/.local/state/nightmare-store/history.jsonl` |
| Instalação real num sistema Arch | PARTIAL | Testada com executor simulado; nunca executada contra o repositório BlackArch (mirrors bloqueados no ambiente de build) |
| Interface gráfica da loja | PLANNED | Hoje é linha de comando (atalho "Security Arsenal" abre o terminal) |

## Regras

- Nada é instalado automaticamente: a ISO leva só o catálogo (cerca de 2 MB), as ferramentas vêm sob demanda.
- Ferramentas marcadas `python2-eol` (1.161) e `broken` (99) não são instaladas, com o motivo explicado.
- Não se mistura APT com pacman: o Kali serve de inventário, não de fonte de pacotes.
- Ferramentas de uso ofensivo mostram o aviso de laboratório próprio ou avaliação autorizada. Nenhuma varredura é executada pela loja.

## Fontes futuras (PLANNED)

- Flatpak/Flathub, AUR (com revisão do PKGBUILD) e AppImage (verificação de origem e integridade).
- Google Play Store: não é um pacote que o projeto possa distribuir. Só seria possível via um contêiner Android (por exemplo Waydroid), instalado e licenciado pelo próprio usuário. Não está implementado nem prometido.
- Repositório próprio assinado de atualizações e feed de avisos (decisão do dono: atualizações de segurança recomendadas para todos, opcionais para o usuário; a chave de assinatura fica fora do painel, de IAs e de conectores, e a publicação exige confirmação humana).

## Atualizar o catálogo

```
git clone --depth 1 https://github.com/BlackArch/blackarch /tmp/blackarch
python3 scripts/gen_blackarch_catalog.py /tmp/blackarch
```

## Loja grafica (v0.7) — PARTIAL

`nightmare-store gui` abre a loja no navegador (somente 127.0.0.1, token aleatorio por execucao, cabecalho `X-Nightmare` e checagem de Origin nos POST).
Secoes: Ferramentas (busca, categoria, origem BlackArch/Arch/Kali), Colecoes, GitHub, Sobre o catalogo e o painel Plano.
A tela nunca instala sozinha: "Instalar no terminal" abre o Konsole com `nightmare-store install ...`, onde ficam a confirmacao digitada (INSTALAR) e a senha do sudo.
GitHub: busca na API publica; "Clonar" abre `nightmare-store github clone dono/repo` (confirmacao CLONAR, clone raso em ~/Projetos/github, nada e compilado nem executado).
Verificado: testes de servidor e um teste em navegador real (busca, plano, abertura do terminal, GitHub com resposta simulada). Nao verificado: uso na ISO, consulta real ao GitHub, instalacao real com pacman.

## v0.7 funcional (2026-12-26)

- Instalar pela tela: confirmacao em janela propria, depois `pkexec nightmare-store install --yes --refresh` (senha de administrador em dialogo do polkit; regra em `desktop/airootfs/etc/polkit-1/rules.d`). `--refresh` inicia o chaveiro se preciso e roda `pacman -Sy` antes (numa ISO live sem bancos sincronizados o install falharia). Registro ao vivo na propria tela. NAO testado com pacman real.
- GitHub: Clonar roda `git clone --depth 1` sozinho (sem pedir confirmacao digitada; ~/Projetos/github). Releases: lista a ultima release publicada e baixa o arquivo escolhido para ~/Downloads/Nightmare (limite 1,5 GB, so https, so arquivos do proprio repositorio, mostra o SHA256, nunca executa). NAO testado contra o GitHub real.
- Ferramentas so do Kali (decisao do dono: pode misturar): `nightmare-store kali-install NOME` ou botao na tela. NAO usa apt nem dpkg (isso corromperia o pacman): baixa o .deb do repositorio do Kali, confere o SHA256 do indice, extrai em ~/.local/opt/nightmare-kali/NOME e cria lancadores em ~/.local/bin. EXPERIMENTAL: dependencias nao sao resolvidas, bibliotecas Debian podem nao casar com o Arch, assinatura GPG do indice nao e verificada (so https). Testado com .deb sintetico, nao com o Kali real.
