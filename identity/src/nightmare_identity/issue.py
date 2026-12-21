"""Login banner (the text shown above the login prompt) and the console colour palette."""

from __future__ import annotations

import textwrap

from .i18n import t

ESC = "\x1b"
# 16-colour console palette: only the project colours (see branding/src/tokens.json).
# index: hex. 1 red, 3 orange, 5 dark red, 6 dark orange, 2/7/10/15 white, 4/8/12 gray, 0 black.
VT_PALETTE = (
    "#050505", "#E32636", "#F5F5F5", "#FF781F", "#A6A6A6", "#9F1423", "#D95716", "#F5F5F5",
    "#A6A6A6", "#E32636", "#F5F5F5", "#FF781F", "#A6A6A6", "#9F1423", "#D95716", "#F5F5F5",
)
WIDTH = 76


def vt_kernel_params(palette: tuple[str, ...] = VT_PALETTE) -> str:
    channels = [[int(c[i : i + 2], 16) for c in palette] for i in (1, 3, 5)]
    names = ("red", "grn", "blu")
    return " ".join(f"vt.default_{n}=" + ",".join(str(v) for v in vals) for n, vals in zip(names, channels))


def _sgr(code: str, text: str, color: bool) -> str:
    return f"{ESC}[{code}m{text}{ESC}[0m" if color else text


def _para(text: str, code: str, color: bool, indent: str = " ") -> list[str]:
    """Wrap to the console width so no line overflows an 80-column screen."""
    return [indent + _sgr(code, line, color) if code else indent + line for line in textwrap.wrap(text, WIDTH - len(indent))]


def render_banner(info: dict, cmdline: str = "", lang: str = "en", color: bool = True, has_accounts: bool = True) -> str:
    version = info.get("version", "?")
    edition = "DEV EDITION" if info.get("edition") == "dev" else "PRODUCTION"
    rule = "-" * WIDTH
    title = "N I G H T M A R E   O S"
    right = f"{version}  {edition}"
    gap = max(2, WIDTH - len(title) - len(right) - 1)
    lines = [
        "",
        " " + _sgr("1;31", title, color) + " " * gap + _sgr("33", right, color),
        " " + _sgr("37", info.get("tagline", "Advanced Operations Platform"), color),
        " " + _sgr("90", rule, color),
    ]
    access = info.get("first_access", {})
    kind = access.get("kind")
    if kind == "public-dev-credentials":
        lines += [
            " " + _sgr("33", t("banner.first_access", lang), color),
            f"   {t('banner.user', lang):<10}" + _sgr("97", str(access.get("user", "")), color),
            f"   {t('banner.password', lang):<10}" + _sgr("97", str(access.get("password", "")), color),
            *_para(t("banner.public_notice", lang) + " " + t("banner.public_notice2", lang), "", color),
            *_para(t("banner.persistence", lang), "90", color),
        ]
    elif kind == "first-run-wizard" and not has_accounts:
        lines += _para(t("banner.wizard", lang), "33", color)
    elif kind == "individual-temporary":
        lines += _para(t("banner.individual", lang), "33", color)
    if "nightmare.mode=recovery" in cmdline.split():
        lines += [" " + _sgr("90", rule, color), *_para(t("banner.recovery", lang), "1;31", color)]
    ai = str(info.get("ai", "NIGHTMARE AI - PLANNED / NOT INSTALLED")).replace("\u2014", "-")
    lines += [
        " " + _sgr("90", rule, color),
        *_para(f"{t('banner.ai', lang)}: {ai}", "90", color),
        " " + _sgr("90", "\\n  \\l", color),
        "",
    ]
    return "\n".join(lines) + "\n"
