# Edição geral, login e Android

## Acesso às ferramentas de segurança
A ISO geral não traz o pacote de ferramentas de segurança. Na Loja, ferramentas do BlackArch e do Kali ficam sob solicitação: o usuário vê o seu Nightmare ID e pede o acesso pelo WhatsApp. O dono assina um código com a chave privada dele e o usuário ativa com sudo nightmare-store unlock CODIGO.
Para o dono: rode scripts/access_codes.py keygen em um aparelho seu, coloque apenas access.pub em store/airootfs/etc/nightmare/ e o número em store/airootfs/etc/nightmare/access.json. A chave privada nunca vai para o repositório.
Limite: isto é uma regra da Loja, não uma trava técnica. O sistema é Linux e quem tem sudo pode usar o pacman diretamente.

## Login com e-mail ou Nightmare ID
Na tela de login vale o nome de usuário, nome@nightmare.local ou o Nightmare ID. A senha é a mesma da conta. Vale na tela gráfica; no console de texto só o nome de usuário. O e-mail é só um identificador local: não existe servidor de e-mail.

## Android e Play Store
O atalho Android e Play Store (nightmare-android) usa o Waydroid. O Android com apps do Google é baixado sob demanda, porque os apps do Google não podem ser distribuídos dentro da ISO. Depois rode nightmare-android certify e registre o aparelho no site do Google. Ainda não testado em boot real.

## Wi-Fi e apps
Ajustes: firmware Marvell e driver Broadcom de volta, economia de energia do Wi-Fi desligada, sem MAC aleatório na busca, sem esperar a rede no boot, carteira KDE desativada, mais espaço gravável no modo ao vivo (cow_spacesize=4G). São correções de causas prováveis, ainda não confirmadas no seu aparelho.
