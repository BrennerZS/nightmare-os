"""Helpers: boot the real GRUB menu of this repository in QEMU and take a screenshot.

The ISO is a throwaway grub-mkrescue image holding the repository's grub.cfg (placeholders filled in
the way mkarchiso does), fonts and theme. It has no kernel: the point is to see the menu rendered by
the real GRUB, in UEFI (OVMF) and in legacy BIOS mode. QEMU runs without KVM (TCG), so it is slow.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image

OVMF_CODE = Path("/usr/share/OVMF/OVMF_CODE_4M.fd")
OVMF_VARS = Path("/usr/share/OVMF/OVMF_VARS_4M.fd")
SUBST = {
    "%ARCHISO_LABEL%": "NIGHTMARE_202612",
    "%INSTALL_DIR%": "arch",
    "%ARCH%": "x86_64",
    "%KERNEL_PARAMS%": "nightmare.edition=dev",
    "%ARCHISO_UUID%": "2026-12-21-00-00-00-00",
    "%ARCHISO_SEARCH_FILENAME%": "/boot/nightmare-test",
}


def available() -> str | None:
    """None when everything is present, otherwise the reason to skip."""
    for tool in ("qemu-system-x86_64", "grub-mkrescue", "xorriso"):
        if not shutil.which(tool):
            return f"{tool} not installed"
    if not (OVMF_CODE.is_file() and OVMF_VARS.is_file()):
        return "OVMF firmware not installed"
    if not Path("/usr/lib/grub/i386-pc").is_dir() or not Path("/usr/lib/grub/x86_64-efi").is_dir():
        return "GRUB platform files (i386-pc, x86_64-efi) not installed"
    return None


def make_iso(repo: Path, work: Path) -> Path:
    stage = work / "stage" / "boot" / "grub"
    stage.mkdir(parents=True)
    shutil.copytree(repo / "branding" / "dist" / "grub", stage, dirs_exist_ok=True)
    text = (repo / "boot" / "grub" / "grub.cfg").read_text(encoding="utf-8")
    for key, value in SUBST.items():
        text = text.replace(key, value)
    text = text.replace("set timeout=3\n", "set timeout=60\n")  # the screenshot needs the menu still on screen
    (stage / "grub.cfg").write_text(text, encoding="utf-8")
    iso = work / "grub-test.iso"
    subprocess.run(["grub-mkrescue", "-o", str(iso), str(work / "stage")], check=True, capture_output=True)
    return iso


def screenshot(iso: Path, out_png: Path, mode: str, delay: float, *, xres: int | None = None, yres: int | None = None, keys: list[str] | None = None) -> Image.Image:
    """Boot `iso` (mode 'uefi' or 'bios'), wait `delay` seconds, send optional monitor keys, take a screenshot."""
    mon = Path(tempfile.mkdtemp(prefix="nmq")) / "m.sock"  # AF_UNIX paths are limited to ~100 bytes
    ppm = out_png.with_suffix(".ppm")
    display = ["-vga", "std"] if xres is None else ["-vga", "none", "-device", f"VGA,xres={xres},yres={yres}"]
    cmd = ["qemu-system-x86_64", "-m", "512", "-cdrom", str(iso), "-boot", "d", "-display", "none", *display, "-monitor", f"unix:{mon},server,nowait", "-serial", "null", "-no-reboot"]
    if mode == "uefi":
        vars_copy = out_png.with_suffix(".vars.fd")
        shutil.copyfile(OVMF_VARS, vars_copy)
        cmd += ["-drive", f"if=pflash,format=raw,readonly=on,file={OVMF_CODE}", "-drive", f"if=pflash,format=raw,file={vars_copy}"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for _ in range(100):
            if mon.exists():
                break
            time.sleep(0.1)
        sock = socket.socket(socket.AF_UNIX)
        sock.connect(str(mon))
        time.sleep(delay)
        for key in keys or []:
            sock.sendall(f"sendkey {key}\n".encode())
            time.sleep(1.0)
        sock.sendall(f"screendump {ppm}\n".encode())
        for _ in range(100):
            if ppm.exists() and ppm.stat().st_size > 1000:
                time.sleep(0.5)
                break
            time.sleep(0.1)
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
    img = Image.open(ppm).convert("RGB")
    img.save(out_png)
    ppm.unlink(missing_ok=True)
    shutil.rmtree(mon.parent, ignore_errors=True)
    return img


def count_close(img: Image.Image, color: tuple[int, int, int], tol: int = 6) -> int:
    r0, g0, b0 = color
    return sum(1 for r, g, b in img.getdata() if abs(r - r0) <= tol and abs(g - g0) <= tol and abs(b - b0) <= tol)
