"""Gaming readiness report: observed facts only. It promises no game will run and bundles no commercial game."""

from __future__ import annotations

from .common import Runner, default_runner

CHECKS = (
    ("Vulkan runtime", ["vulkaninfo", "--summary"]),
    ("steam available in repositories", ["pacman", "-Si", "steam"]),
    ("gamemode available in repositories", ["pacman", "-Si", "gamemode"]),
    ("lib32-mesa available in repositories", ["pacman", "-Si", "lib32-mesa"]),
)
DISCLAIMER = "No compatibility is promised. Games must be obtained under their own licence; none is shipped."


def report(run: Runner = default_runner) -> list[dict]:
    out = []
    for label, cmd in CHECKS:
        r = run(cmd)
        out.append({"check": label, "ok": r.returncode == 0, "detail": (r.stderr.strip() if r.returncode else "found")[:120]})
    return out
