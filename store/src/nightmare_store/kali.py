"""Kali-only tools, EXPERIMENTAL and isolated.

Owner decision (2026-12-26): tools that exist only in Kali may be taken from Kali's own repository. Nightmare OS does
not run APT or dpkg (that would corrupt pacman's view of the system). Instead the .deb is downloaded, checked against the
SHA256 in Kali's package index, and unpacked into the user's home (~/.local/opt/nightmare-kali/<package>), with small
launchers in ~/.local/bin. Nothing outside the home is touched and no root is needed.
Limits: dependencies are NOT resolved (they are listed), Debian libraries may not match Arch, and the index is trusted
through HTTPS only (its GPG signature is not verified here). Some tools will therefore not start.
"""

from __future__ import annotations

import hashlib
import io
import lzma
import re
import stat
import tarfile
from pathlib import Path
from typing import Callable

BASE = "https://http.kali.org/kali/"
INDEX = BASE + "dists/kali-rolling/main/binary-amd64/Packages.xz"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9+.-]{0,100}$")
MAX_DEB = 300_000_000
MAX_UNPACKED = 1_500_000_000
BIN_DIRS = ("usr/bin", "usr/sbin", "usr/games", "bin", "sbin")


class KaliError(Exception):
    pass


def parse_index(text: str) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for block in text.split("\n\n"):
        rec: dict[str, str] = {}
        key = ""
        for line in block.splitlines():
            if line[:1] in (" ", "\t"):
                if key:
                    rec[key] += "\n" + line.strip()
            elif ":" in line:
                key, _, val = line.partition(":")
                rec[key] = val.strip()
        if "Package" in rec and "Filename" in rec and "SHA256" in rec:
            out[rec["Package"]] = rec
    return out


def read_ar(data: bytes) -> dict[str, bytes]:
    if not data.startswith(b"!<arch>\n"):
        raise KaliError("nao e um arquivo .deb")
    pos, members = 8, {}
    while pos + 60 <= len(data):
        hdr = data[pos:pos + 60]
        name = hdr[:16].decode("ascii", "replace").strip().rstrip("/")
        try:
            size = int(hdr[48:58].decode().strip())
        except ValueError as exc:
            raise KaliError(".deb corrompido") from exc
        pos += 60
        members[name] = data[pos:pos + size]
        pos += size + (size & 1)
    return members


def safe_extract(tar_bytes: bytes, compression: str, dest: Path) -> list[str]:
    """Unpacks regular files, directories and in-prefix symlinks only. Returns extracted relative paths."""
    if compression == "xz":
        raw = lzma.decompress(tar_bytes)
    elif compression == "":
        raw = tar_bytes
    elif compression in ("gz", "bz2"):
        raw = tar_bytes  # tarfile handles it below
    else:
        raise KaliError(f"compressao nao suportada: {compression}")
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    done: list[str] = []
    total = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as tf:
        for m in tf:
            rel = m.name[2:] if m.name.startswith("./") else m.name
            if rel in ("", "."):
                continue
            if not rel:
                continue
            target = (root / rel)
            if ".." in Path(rel).parts or m.name.startswith("/") or not str(target.resolve()).startswith(str(root)):
                raise KaliError(f"caminho inseguro no pacote: {m.name}")
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif m.isreg():
                total += m.size
                if total > MAX_UNPACKED:
                    raise KaliError("pacote descompactado grande demais")
                target.parent.mkdir(parents=True, exist_ok=True)
                f = tf.extractfile(m)
                assert f is not None
                target.write_bytes(f.read())
                mode = m.mode & 0o755  # never setuid/setgid/sticky, never world-writable
                target.chmod(mode | 0o600)
                done.append(rel)
            elif m.issym():
                link = Path(m.linkname)
                resolved = (target.parent / link).resolve() if not link.is_absolute() else (root / str(link).lstrip("/")).resolve()
                if not str(resolved).startswith(str(root)):
                    continue  # symlinks leaving the prefix are skipped
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.is_symlink() or target.exists():
                    target.unlink()
                target.symlink_to(m.linkname if not link.is_absolute() else root / str(link).lstrip("/"))
            # hard links, devices and fifos are ignored on purpose
    return done


def data_member(members: dict[str, bytes]) -> tuple[bytes, str]:
    for name, blob in members.items():
        m = re.fullmatch(r"data\.tar(?:\.(xz|gz|bz2))?", name)
        if m:
            return blob, m.group(1) or ""
    raise KaliError("o .deb nao tem data.tar")


def install(name: str, home: Path, fetch: Callable[[str, int], bytes], emit: Callable[[str], None]) -> int:
    if not NAME_RE.match(name):
        raise KaliError("nome de pacote invalido")
    emit("EXPERIMENTAL: pacote do Kali extraido em pasta isolada, sem apt/dpkg e sem root.")
    emit("Baixando o indice de pacotes do Kali (https)...")
    index = parse_index(lzma.decompress(fetch(INDEX, 80_000_000)).decode("utf-8", "replace"))
    rec = index.get(name)
    if rec is None:
        emit(f"{name}: nao encontrado no indice kali-rolling/amd64.")
        return 2
    emit(f"Encontrado {name} {rec.get('Version', '')}. Baixando {rec['Filename']}...")
    blob = fetch(BASE + rec["Filename"], MAX_DEB)
    if hashlib.sha256(blob).hexdigest() != rec["SHA256"]:
        emit("SHA256 do .deb nao confere com o indice. Instalacao abortada.")
        return 3
    emit("SHA256 confere com o indice.")
    tar_bytes, comp = data_member(read_ar(blob))
    prefix = home / ".local" / "opt" / "nightmare-kali" / name
    files = safe_extract(tar_bytes, comp, prefix)
    bin_dir = home / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    libs = ":".join(str(prefix / d) for d in ("usr/lib/x86_64-linux-gnu", "usr/lib", "lib/x86_64-linux-gnu") if (prefix / d).is_dir())
    made = []
    for rel in files:
        p = Path(rel)
        if str(p.parent) in BIN_DIRS and (prefix / rel).stat().st_mode & stat.S_IXUSR:
            launcher = bin_dir / p.name
            if launcher.exists() and not launcher.is_symlink() and "nightmare-kali" not in launcher.read_text(errors="ignore"):
                emit(f"ja existe {launcher}; nao sobrescrito")
                continue
            launcher.write_text(f'#!/bin/sh\n# nightmare-kali launcher\nLD_LIBRARY_PATH="{libs}${{LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}}" exec "{prefix / rel}" "$@"\n', encoding="utf-8")
            launcher.chmod(0o755)
            made.append(p.name)
    emit(f"{len(files)} arquivos em {prefix}")
    emit("Comandos criados em ~/.local/bin: " + (", ".join(made) or "nenhum"))
    deps = rec.get("Depends", "")
    if deps:
        emit("Dependencias declaradas (NAO resolvidas automaticamente): " + deps[:600])
    emit("Se o programa nao abrir, falta uma biblioteca do Debian ou ha incompatibilidade com o Arch.")
    return 0
