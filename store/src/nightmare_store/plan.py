"""Install plans. A plan only describes; nothing runs without explicit confirmation (see run_plan)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from . import access
from .catalog import Catalog

NAME_RE = re.compile(r"^[A-Za-z0-9@._+-]{1,128}$")
LARGE_PLAN = 300
REASONS = {
    "python2-eol": "depende de Python 2 (fim de vida): nao e instalado",
    "broken": "marcado como quebrado pelos mantenedores do BlackArch",
    "kali-only": "existe so no Kali (APT); Nightmare OS nao mistura APT com pacman",
    "unknown": "nao consta no catalogo",
    "invalid": "nome de pacote invalido",
}


@dataclass
class Plan:
    install: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    large: bool = False

    def command(self, noconfirm: bool = False) -> list[str]:
        return ["pacman", "-S", "--needed", *(["--noconfirm"] if noconfirm else []), "--"] + self.install


def make_plan(cat: Catalog, names: Sequence[str]) -> Plan:
    plan = Plan()
    seen: set[str] = set()
    offensive = False
    for raw in names:
        if raw in seen:
            continue
        seen.add(raw)
        if not NAME_RE.match(raw):
            plan.skipped.append((raw, REASONS["invalid"]))
            continue
        e = cat.by_name.get(raw)
        if e is None:
            hint = cat.similar(raw)
            plan.skipped.append((raw, REASONS["unknown"] + (f"; parecidos: {', '.join(hint)}" if hint else "")))
        elif not e.installable:
            hint = cat.similar(raw)
            extra = f"; alternativas: {', '.join(hint)}" if hint else ""
            plan.skipped.append((raw, REASONS[e.status] + extra))
        elif access.locked(e.sources):
            plan.skipped.append((raw, access.REASON))
        else:
            plan.install.append(raw)
            offensive = offensive or e.offensive
    if offensive:
        plan.notices.append("Ferramentas de uso ofensivo: use apenas em laboratorio proprio ou em avaliacao autorizada por escrito. "
                            "Nenhum teste contra terceiros deve ser feito sem autorizacao.")
    plan.large = len(plan.install) > LARGE_PLAN
    if plan.large:
        plan.notices.append(f"Plano grande ({len(plan.install)} pacotes): exige --allow-large e muito espaco em disco.")
    return plan


def history_path() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "nightmare-store" / "history.jsonl"


def record(event: dict, path: Path | None = None) -> None:
    p = path or history_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": int(time.time()), **event}, ensure_ascii=False) + "\n")


def prepare_steps(refresh: bool, keyring_ready: bool) -> list[list[str]]:
    """Commands that make a fresh live system able to install: keyring and package databases."""
    steps: list[list[str]] = []
    if refresh and not keyring_ready:
        steps += [["pacman-key", "--init"], ["pacman-key", "--populate", "archlinux", "blackarch"]]
    if refresh:
        steps.append(["pacman", "-Sy", "--noconfirm"])
    return steps


def run_plan(plan: Plan, confirmed: bool, allow_large: bool = False, runner: Callable[[list[str]], int] | None = None,
             hist: Path | None = None, refresh: bool = False, noconfirm: bool = False,
             keyring_ready: bool | None = None) -> int:
    """Runs pacman only when confirmed is True. Returns the pacman exit code, or 2 when refused."""
    if not plan.install:
        return 2
    if not confirmed:
        return 2
    if plan.large and not allow_large:
        return 2
    run = runner or (lambda c: subprocess.run(c, check=False).returncode)
    sudo = ["sudo"] if os.geteuid() != 0 and runner is None else []
    if keyring_ready is None:
        keyring_ready = Path("/etc/pacman.d/gnupg/trustdb.gpg").exists()
    for step in prepare_steps(refresh, keyring_ready):
        code = run(sudo + step)
        if code != 0:
            record({"op": "prepare", "step": step, "exit": code}, hist)
            return code
    code = run(sudo + plan.command(noconfirm))
    record({"op": "install", "packages": plan.install, "exit": code}, hist)
    return code
