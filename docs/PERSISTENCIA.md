# Persistência no pendrive

Sem persistência, o sistema Live grava na memória RAM e perde tudo ao desligar. Com persistência, arquivos,
programas, jogos e configurações ficam salvos. O espaço vem do **pendrive ou SSD**, não da ISO:
para ter **120 GB livres**, use um de **256 GB** (de preferência SSD USB 3; pendrive lento deixa os jogos lentos).
Num de 128 GB sobram cerca de 110 GB.

## Caminho 1: Ventoy (sem mexer em partições à mão)

1. Instale o Ventoy no pendrive (isso apaga o pendrive) e copie a ISO para ele.
2. Crie um arquivo de persistência do tamanho desejado com o rótulo `vtoycow`. No Linux:
   `sudo sh CreatePersistentImg.sh -s 122880 -l vtoycow` (dá cerca de 120 GB livres; pede pendrive de 256 GB).
   Em pendrive de 128 GB, use `-s 110000`.
3. Ligue o arquivo à ISO no plugin de persistência do Ventoy (`ventoy/ventoy.json` ou VentoyPlugson).
4. No menu do Ventoy, escolha a ISO e depois o arquivo de persistência.

## Caminho 2: Rufus (modo DD) ou dd

1. Grave a ISO no pendrive.
2. No espaço livre **do pendrive**, crie uma partição **ext4** com o rótulo `NIGHTMARE_DATA`
   (KDE Partition Manager, no próprio sistema Live, ou outro Linux). Confira duas vezes o disco escolhido:
   mexer no disco errado apaga dados. O sistema nunca faz isso sozinho.
3. Reinicie e escolha **Live com persistência** no menu de boot.

Se a partição não existir, essa opção para num console de emergência; reinicie e escolha a opção normal.

## Limites

- Testado só em máquina virtual, pelo caminho 2: num disco virtual de 129 GB sobraram 120 GB livres.
  Em pendrive real e com o Ventoy ainda não foi testado.
- A persistência não é criptografada: quem pegar o pendrive lê os arquivos.
- Ao trocar de versão da ISO, faça cópia dos arquivos e formate a partição de novo.

Se o menu não encontrar a partição `NIGHTMARE_DATA`, ele avisa e liga **sem** persistência (nada é salvo).
