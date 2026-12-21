"""Tiny message catalogue (English and Brazilian Portuguese)."""

from __future__ import annotations

import os

MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "banner.first_access": "FIRST ACCESS - public development credentials",
        "banner.user": "user",
        "banner.password": "password",
        "banner.public_notice": "These credentials are PUBLIC. Change the password at your first login:",
        "banner.public_notice2": "administrative rights are only granted after that. Never use them for remote access.",
        "banner.persistence": "Live boot without persistence: a changed password is lost on reboot.",
        "banner.wizard": "No account exists yet. The first-run setup will ask you to create the owner account.",
        "banner.individual": "Temporary credentials were generated for this image at build time (not stored in it).",
        "banner.recovery": "RECOVERY MODE - verbose console. Login is still required.",
        "banner.ai": "AI",
        "banner.login": "login:",
        "pw.too-short": "password must have at least {n} characters",
        "pw.too-few-classes": "password must mix at least {n} of: lowercase, uppercase, digits, symbols",
        "pw.too-many-repeats": "password repeats the same character more than {n} times in a row",
        "pw.contains-username": "password must not contain the user name",
        "pw.contains-badword": "password contains a forbidden word",
        "pw.too-similar-to-old": "new password is too similar to the old one",
        "pw.control-chars": "password must not contain control characters",
        "pw.public-password": "this is a public password and cannot be used",
        "owner.denied": "denied: your role '{role}' does not have the permission '{perm}'",
        "owner.mfa_required": "this operation needs a second factor. Enrol one first: nightmare-owner mfa enroll",
        "owner.mfa_prompt": "Authenticator code: ",
        "owner.mfa_failed": "second factor rejected",
        "owner.confirm_failed": "confirmation text did not match; nothing was changed",
        "owner.done": "done",
        "owner.need_root": "this command must run as root (use sudo)",
    },
    "pt": {
        "banner.first_access": "PRIMEIRO ACESSO - credenciais publicas da edicao de desenvolvimento",
        "banner.user": "usuario",
        "banner.password": "senha",
        "banner.public_notice": "Estas credenciais sao PUBLICAS. Troque a senha no primeiro login:",
        "banner.public_notice2": "direitos administrativos so sao concedidos depois disso. Nunca use para acesso remoto.",
        "banner.persistence": "Boot live sem persistencia: a senha trocada se perde ao reiniciar.",
        "banner.wizard": "Ainda nao existe conta. A configuracao inicial vai pedir para criar a conta dona (owner).",
        "banner.individual": "Credenciais temporarias foram geradas para esta imagem no build (nao ficam nela).",
        "banner.recovery": "MODO DE RECUPERACAO - console detalhado. O login continua obrigatorio.",
        "banner.ai": "IA",
        "banner.login": "login:",
        "pw.too-short": "a senha precisa ter pelo menos {n} caracteres",
        "pw.too-few-classes": "a senha precisa misturar pelo menos {n} de: minusculas, maiusculas, digitos, simbolos",
        "pw.too-many-repeats": "a senha repete o mesmo caractere mais de {n} vezes seguidas",
        "pw.contains-username": "a senha nao pode conter o nome do usuario",
        "pw.contains-badword": "a senha contem uma palavra proibida",
        "pw.too-similar-to-old": "a nova senha e parecida demais com a antiga",
        "pw.control-chars": "a senha nao pode conter caracteres de controle",
        "pw.public-password": "esta e uma senha publica e nao pode ser usada",
        "owner.denied": "negado: seu papel '{role}' nao tem a permissao '{perm}'",
        "owner.mfa_required": "esta operacao exige segundo fator. Cadastre um antes: nightmare-owner mfa enroll",
        "owner.mfa_prompt": "Codigo do autenticador: ",
        "owner.mfa_failed": "segundo fator recusado",
        "owner.confirm_failed": "o texto de confirmacao nao confere; nada foi alterado",
        "owner.done": "feito",
        "owner.need_root": "este comando precisa rodar como root (use sudo)",
    },
}


def pick_language(env: dict[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    for key in ("NM_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = env.get(key, "")
        if value:
            return "pt" if value.lower().startswith("pt") else "en"
    return "en"


def t(key: str, lang: str = "en", **kwargs: object) -> str:
    table = MESSAGES.get(lang) or MESSAGES["en"]
    text = table.get(key) or MESSAGES["en"].get(key) or key
    return text.format(**kwargs) if kwargs else text
