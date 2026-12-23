"""PASSIVE Modbus/TCP analysis of a capture file (pcap). This module contains no network sending code:
it reads a file and reports. It cannot write to a controller (see NIST SP 800-82, IEC 62443 guidance)."""

from __future__ import annotations

import struct
from collections import Counter
from pathlib import Path

READ_CODES = {1: "read coils", 2: "read discrete inputs", 3: "read holding registers", 4: "read input registers"}
WRITE_CODES = {5: "write single coil", 6: "write single register", 15: "write multiple coils", 16: "write multiple registers", 22: "mask write register", 23: "read/write multiple registers"}


def iter_packets(data: bytes):
    if len(data) < 24:
        raise ValueError("not a pcap file")
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        end = "<"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        end = ">"
    else:
        raise ValueError("not a classic pcap file (pcapng is not supported)")
    pos = 24
    while pos + 16 <= len(data):
        _, _, incl, _ = struct.unpack(end + "IIII", data[pos : pos + 16])
        pos += 16
        yield data[pos : pos + incl]
        pos += incl


def analyze(path: Path, port: int = 502) -> dict:
    functions: Counter[str] = Counter()
    writes: list[dict] = []
    flows: Counter[str] = Counter()
    for pkt in iter_packets(path.read_bytes()):
        if len(pkt) < 54 or pkt[12:14] != b"\x08\x00":
            continue
        ihl = (pkt[14] & 0x0F) * 4
        if pkt[14 + 9] != 6:
            continue
        tcp = 14 + ihl
        sport, dport = struct.unpack(">HH", pkt[tcp : tcp + 4])
        if dport != port:  # requests only: toward the server
            continue
        off = ((pkt[tcp + 12] >> 4) & 0xF) * 4
        pdu = pkt[tcp + off :]
        if len(pdu) < 8:
            continue
        _, proto, _, unit, fc = struct.unpack(">HHHBB", pdu[:8])
        if proto != 0:
            continue
        src = ".".join(map(str, pkt[26:30]))
        dst = ".".join(map(str, pkt[30:34]))
        name = READ_CODES.get(fc) or WRITE_CODES.get(fc) or f"function {fc}"
        functions[name] += 1
        flows[f"{src} -> {dst}:{dport}"] += 1
        if fc in WRITE_CODES:
            writes.append({"src": src, "dst": dst, "unit": unit, "function": name})
    return {"functions": dict(functions), "flows": dict(flows), "writes": writes, "note": "passive analysis of a capture file; nothing was sent"}
