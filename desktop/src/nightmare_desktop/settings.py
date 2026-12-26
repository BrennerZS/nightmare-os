"""Settings Center backend: reads the real state of the machine, applies only a small set of safe changes.

Every page is read from /proc, /sys, /etc or from fixed commands (no shell, short timeouts). A missing tool or file
shows as "unavailable", never as an invented value. Only timezone, hostname and keyboard layout can be changed here,
each with a validated argument and an explicit confirmation by the caller.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Callable

Runner = Callable[[list[str]], str | None]
PAGES = ("system", "devices", "network", "personalization", "apps", "accounts", "security", "storage", "power", "accessibility", "datetime", "language", "updates")
NAME_RE = re.compile(r"^[A-Za-z0-9._+/-]{1,64}$")
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
KEYMAP_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
NA = "indisponivel"


def default_runner(argv: list[str]) -> str | None:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=5, check=False)  # noqa: S603 - fixed argv, no shell
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _kv(text: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out.setdefault(k.strip(), v.strip())
    return out


def _json(run: Runner, argv: list[str]):
    raw = run(argv)
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def page_system(root: Path, run: Runner) -> dict:
    cpu = _kv(_read(root / "proc/cpuinfo"))
    mem = {k: v for k, v in _kv(_read(root / "proc/meminfo")).items() if k in ("MemTotal", "MemAvailable", "SwapTotal")}
    up = (_read(root / "proc/uptime") or "").split()
    os_rel = _kv((_read(root / "etc/os-release") or "").replace("=", ":"))
    return {
        "Sistema": os_rel.get("PRETTY_NAME", NA).strip('"'),
        "Kernel": (_read(root / "proc/sys/kernel/osrelease") or NA),
        "Host": (_read(root / "etc/hostname") or NA),
        "CPU": cpu.get("model name", NA),
        "Nucleos logicos": str(sum(1 for ln in (_read(root / "proc/cpuinfo") or "").splitlines() if ln.startswith("processor"))) or NA,
        "Memoria total": mem.get("MemTotal", NA),
        "Memoria disponivel": mem.get("MemAvailable", NA),
        "Swap": mem.get("SwapTotal", NA),
        "Tempo ligado (s)": up[0] if up else NA,
        "Placa-mae": (_read(root / "sys/class/dmi/id/board_name") or NA),
        "Fabricante": (_read(root / "sys/class/dmi/id/sys_vendor") or NA),
        "Firmware": "UEFI" if (root / "sys/firmware/efi").exists() else "BIOS (ou desconhecido)",
        "Virtualizacao": (run(["systemd-detect-virt"]) or NA).strip(),
        "GPU": _gpu(run),
    }


def _gpu(run: Runner) -> str:
    out = run(["lspci"]) or ""
    gpus = [ln.split(": ", 1)[-1] for ln in out.splitlines() if re.search(r"VGA|3D|Display", ln)]
    return "; ".join(gpus) or NA


def page_devices(root: Path, run: Runner) -> dict:
    usb = []
    base = root / "sys/bus/usb/devices"
    if base.is_dir():
        for d in sorted(base.iterdir()):
            prod = _read(d / "product")
            if prod:
                usb.append(f"{prod} ({_read(d / 'manufacturer') or '?'})")
    bt = [p.name for p in (root / "sys/class/bluetooth").glob("hci*")] if (root / "sys/class/bluetooth").is_dir() else []
    return {"USB": usb or [NA], "Bluetooth": bt or [NA], "Audio": (run(["pactl", "list", "short", "sinks"]) or NA).strip()}


def page_network(root: Path, run: Runner) -> dict:
    links = _json(run, ["ip", "-j", "addr"]) or []
    ifaces = {l.get("ifname", "?"): {"estado": l.get("operstate", "?"), "mac": l.get("address", "?"),
                                     "enderecos": [a.get("local") for a in l.get("addr_info", [])]} for l in links}
    routes = _json(run, ["ip", "-j", "route"]) or []
    dns = [ln.split()[1] for ln in (_read(root / "etc/resolv.conf") or "").splitlines() if ln.startswith("nameserver") and len(ln.split()) > 1]
    return {"Interfaces": ifaces or NA, "Rotas": [f"{r.get('dst')} via {r.get('gateway', '-')} dev {r.get('dev')}" for r in routes] or [NA], "DNS": dns or [NA]}


def page_personalization(root: Path, run: Runner) -> dict:
    def kr(group: str, key: str) -> str:
        return (run(["kreadconfig6", "--group", group, "--key", key]) or NA).strip() or NA
    return {"Tema global": kr("KDE", "LookAndFeelPackage"), "Esquema de cores": kr("General", "ColorScheme"), "Fonte": kr("General", "font")}


def page_apps(root: Path, run: Runner) -> dict:
    home = Path(os.environ.get("HOME", "/root"))
    auto = sorted(p.stem for d in (root / "etc/xdg/autostart", root / home.relative_to("/") / ".config/autostart") if d.is_dir() for p in d.glob("*.desktop"))
    pk = run(["pacman", "-Qq"])
    return {"Programas instalados (pacman)": len(pk.split()) if pk else NA, "Inicializacao automatica": auto or [NA]}


def page_accounts(root: Path, run: Runner) -> dict:
    users = []
    for ln in (_read(root / "etc/passwd") or "").splitlines():
        f = ln.split(":")
        if len(f) == 7 and 1000 <= int(f[2] or 0) < 60000:
            users.append(f"{f[0]} (uid {f[2]})")
    groups = [ln.split(":")[0] for ln in (_read(root / "etc/group") or "").splitlines() if ln.startswith("nm-")]
    return {"Usuarios locais": users or [NA], "Grupos Nightmare": groups or [NA]}


def page_security(root: Path, run: Runner) -> dict:
    def active(unit: str) -> str:
        return (run(["systemctl", "is-active", unit]) or "inativo ou indisponivel").strip()
    return {"Firewall (nftables)": active("nftables"), "Auditoria (auditd)": active("auditd"), "SSH": active("sshd"),
            "Politica Nightmare": "presente" if (root / "etc/nightmare/policy.json").exists() or (root / "etc/nightmare").exists() else NA}


def page_storage(root: Path, run: Runner) -> dict:
    data = _json(run, ["lsblk", "-J", "-o", "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS,RM"]) or {}
    return {"Dispositivos": data.get("blockdevices") or NA}


def page_power(root: Path, run: Runner) -> dict:
    out: dict = {}
    base = root / "sys/class/power_supply"
    if base.is_dir():
        for d in sorted(base.iterdir()):
            out[d.name] = {"tipo": _read(d / "type") or NA, "capacidade %": _read(d / "capacity") or NA, "estado": _read(d / "status") or NA}
    return {"Fontes de energia": out or "nenhuma bateria detectada", "Perfil": (run(["powerprofilesctl", "get"]) or NA).strip()}


def page_accessibility(root: Path, run: Runner) -> dict:
    return {"Leitor de tela (orca)": "instalado" if run(["which", "orca"]) else "nao instalado", "Teclado virtual": "instalado" if run(["which", "maliit-keyboard"]) else "nao instalado"}


def page_datetime(root: Path, run: Runner) -> dict:
    return {"Fuso horario": (run(["timedatectl", "show", "-p", "Timezone", "--value"]) or NA).strip(), "NTP": (run(["timedatectl", "show", "-p", "NTP", "--value"]) or NA).strip()}


def page_language(root: Path, run: Runner) -> dict:
    return {"Idioma": ((_kv((_read(root / "etc/locale.conf") or "").replace("=", ":"))).get("LANG", NA)), "Teclado (console)": ((_kv((_read(root / "etc/vconsole.conf") or "").replace("=", ":"))).get("KEYMAP", NA))}


def page_updates(root: Path, run: Runner) -> dict:
    return {"Pacotes com atualizacao (base local, sem sincronizar)": len((run(["pacman", "-Qu"]) or "").splitlines()) if run(["pacman", "-Qu"]) is not None else NA,
            "Observacao": "Atualizacoes assinadas do projeto e feed de avisos ainda nao existem (planejado)."}


HANDLERS = {n: globals()[f"page_{n}"] for n in PAGES}


def read_page(name: str, root: Path | str = "/", run: Runner | None = None) -> dict:
    if name not in HANDLERS:
        raise KeyError(name)
    return HANDLERS[name](Path(root), run or default_runner)


# ------------------------------------------------------------------ applying (CLI only, caller confirms)


def apply_change(kind: str, value: str, confirmed: bool, root: Path | str = "/", run: Callable[[list[str]], int] | None = None) -> int:
    """Changes one setting. Returns 0 on success, 2 when refused (not confirmed or invalid value), else the tool's code."""
    if not confirmed:
        return 2
    if kind == "timezone":
        if not NAME_RE.match(value) or ".." in value or not (Path(root) / "usr/share/zoneinfo" / value).is_file():
            return 2
        argv = ["timedatectl", "set-timezone", value]
    elif kind == "hostname":
        if not HOST_RE.match(value):
            return 2
        argv = ["hostnamectl", "set-hostname", value]
    elif kind == "keymap":
        if not KEYMAP_RE.match(value):
            return 2
        argv = ["localectl", "set-keymap", value]
    else:
        return 2
    if os.geteuid() != 0 and run is None:
        argv = ["sudo"] + argv
    return (run or (lambda a: subprocess.run(a, check=False).returncode))(argv)
