"""NMEA 0183 analysis, receive-only. Reads sentences from a file; it can neither transmit nor spoof.
Reports fix quality, satellites and physically implausible jumps (a possible sign of interference)."""

from __future__ import annotations

import math
from pathlib import Path


def checksum_ok(sentence: str) -> bool:
    s = sentence.strip()
    if not s.startswith("$") or "*" not in s:
        return False
    body, _, cs = s[1:].partition("*")
    calc = 0
    for ch in body:
        calc ^= ord(ch)
    try:
        return calc == int(cs[:2], 16)
    except ValueError:
        return False


def _deg(value: str, hemi: str) -> float | None:
    if not value or not hemi:
        return None
    dot = value.index(".")
    d, m = float(value[: dot - 2]), float(value[dot - 2 :])
    out = d + m / 60
    return -out if hemi in "SW" else out


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _secs(t: str) -> float:
    return int(t[0:2]) * 3600 + int(t[2:4]) * 60 + float(t[4:])


def analyze(path: Path, max_speed_ms: float = 340.0) -> dict:
    bad = 0
    fixes: list[tuple[float, float, float]] = []
    quality: dict[str, int] = {}
    min_sats, issues = None, []
    for line in path.read_text(encoding="ascii", errors="replace").splitlines():
        if not line.startswith("$"):
            continue
        if not checksum_ok(line):
            bad += 1
            continue
        f = line[1 : line.index("*")].split(",")
        if f[0][2:] == "GGA" and len(f) > 7 and f[1]:
            quality[f[6]] = quality.get(f[6], 0) + 1
            sats = int(f[7] or 0)
            min_sats = sats if min_sats is None else min(min_sats, sats)
            lat, lon = _deg(f[2], f[3]), _deg(f[4], f[5])
            if lat is not None and lon is not None and f[6] != "0":
                fixes.append((_secs(f[1]), lat, lon))
    for (t0, la0, lo0), (t1, la1, lo1) in zip(fixes, fixes[1:]):
        dt = t1 - t0
        if dt <= 0:
            issues.append(f"time did not advance ({t0:.0f}s -> {t1:.0f}s)")
            continue
        speed = haversine_m((la0, lo0), (la1, lo1)) / dt
        if speed > max_speed_ms:
            issues.append(f"implausible jump: {speed:.0f} m/s between consecutive fixes")
    return {"sentences_bad_checksum": bad, "fixes": len(fixes), "gga_quality_counts": quality, "min_satellites": min_sats, "anomalies": issues, "note": "receive-only analysis; anomalies are indications, not proof of interference"}
