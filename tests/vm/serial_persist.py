#!/usr/bin/env python3
"""Logs in on the VM's serial console and checks live persistence.

Usage: serial_persist.py SOCKET write|read. Used by the desktop-check workflow only (a virtual disk).
"""

from __future__ import annotations

import re
import socket
import sys
import time


def main(path: str, mode: str) -> int:
    s = socket.socket(socket.AF_UNIX)
    s.connect(path)
    s.settimeout(2)
    log = ""

    def wait(pattern: str, timeout: int, poke: bool = False) -> None:
        nonlocal log
        end, start = time.time() + timeout, len(log)
        while time.time() < end:
            try:
                chunk = s.recv(4096).decode("utf-8", "replace")
                log += chunk
                sys.stdout.write(chunk)
                sys.stdout.flush()
            except TimeoutError:
                if poke:
                    s.sendall(b"\n")
                    time.sleep(3)
            if re.search(pattern, log[start:]):
                return
        raise SystemExit(f"\nTIMEOUT waiting for {pattern!r}")

    def send(text: str) -> None:
        s.sendall(text.encode() + b"\n")

    wait(r"login: ", 420)
    send("Secret")
    wait(r"(?i)(password|senha): ?", 60)
    send("Legion")  # public development account
    wait(r"\$ ", 90)
    send("findmnt -no SOURCE,FSTYPE /run/archiso/cowspace; df -h --output=size,used,avail /run/archiso/cowspace; echo CHECK-$((1+1))")
    wait(r"CHECK-2", 60)
    if mode == "write":
        send("echo salvo > ~/marcador.txt; sync; echo WROTE-$((1+1))")
        wait(r"WROTE-2", 60)
    else:
        send("echo MARK=$(cat ~/marcador.txt 2>/dev/null); echo DONE-$((1+1))")
        wait(r"DONE-2", 60)
        if "MARK=salvo" not in log:
            raise SystemExit("\nPERSISTENCE FAILED: marker not found after reboot")
        print("\nPERSISTENCE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
