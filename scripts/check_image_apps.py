#!/usr/bin/env python3
"""Check that every menu entry and enabled service in a mounted image can start.

Usage: sudo python3 -I scripts/check_image_apps.py <image root>
Reports programs that do not exist, shared libraries that do not resolve and
dangling systemd links. It does not open any window.
"""
import os
import shlex
import subprocess
import sys
from pathlib import Path

PATHS = ("usr/bin", "usr/sbin", "bin", "usr/lib")


def resolve(root, name):
    if name.startswith("/"):
        candidates = [root / name.lstrip("/")]
    else:
        candidates = [root / base / name for base in PATHS]
    for path in candidates:
        for _ in range(10):  # follow symlinks inside the image, not on the host
            if not path.is_symlink():
                break
            target = path.readlink()
            path = root / str(target).lstrip("/") if target.is_absolute() else path.parent / target
        if path.is_file():
            return path
    return None


def entry(path):
    values, section = {}, ""
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("["):
            section = line.strip()
        elif section == "[Desktop Entry]" and "=" in line:
            key, _, value = line.partition("=")
            values.setdefault(key.strip(), value.strip())
    return values


def missing_libs(root, binary):
    with binary.open("rb") as handle:
        if handle.read(4) != b"\x7fELF":
            return []
    inside = "/" + str(binary.relative_to(root))
    out = subprocess.run(["chroot", str(root), "/usr/bin/ldd", inside], capture_output=True, text=True, timeout=60)
    return [line.split()[0] for line in out.stdout.splitlines() if "not found" in line]


def main(root):
    problems, checked = [], 0
    folders = ("usr/share/applications", "usr/share/nightmare/arsenal-menu")
    for desktop in sorted(p for folder in folders for p in (root / folder).rglob("*.desktop") if not (p.is_symlink() and folder == folders[0] and "arsenal-menu" in str(p.readlink()))):
        values = entry(desktop)
        if values.get("NoDisplay") == "true" or values.get("Hidden") == "true" or values.get("Type") != "Application":
            continue
        try:
            command = shlex.split(values.get("Exec", ""))
        except ValueError:
            command = []
        while command and (command[0] == "env" or "=" in command[0]):
            command = command[1:]
        if not command:
            if values.get("DBusActivatable") != "true":
                problems.append(f"{desktop.name}: no Exec")
            continue
        checked += 1
        programs = [command[0]]
        if Path(command[0]).name == "konsole" and "-e" in command:
            programs.append(command[command.index("-e") + 1])
        for program in programs:
            binary = resolve(root, program)
            if binary is None:
                hidden = " (hidden by TryExec)" if values.get("TryExec") else ""
                problems.append(f"{desktop.name}: program not found: {program}{hidden}")
                continue
            for lib in missing_libs(root, binary):
                problems.append(f"{desktop.name}: {program} is missing library {lib}")
    for link in sorted((root / "etc/systemd/system").rglob("*")):
        if link.is_symlink() and link.parent.suffix in (".wants", ".requires"):
            target = str(link.readlink())
            if target != "/dev/null" and resolve(root, target if target.startswith("/") else "/" + os.path.normpath(link.parent.relative_to(root) / target)) is None:
                problems.append(f"enabled unit without a file: {link.name}")
    print(f"menu entries checked: {checked}")
    for problem in problems:
        print("PROBLEM", problem)
    print(f"problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
