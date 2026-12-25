"""Fixed session actions for the launcher's power row. No user-supplied strings reach a command."""

from __future__ import annotations

import subprocess

ACTIONS: dict[str, tuple[str, ...]] = {
    "lock": ("loginctl", "lock-session"),
    "logout": ("qdbus6", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown.logout"),
    "reboot": ("systemctl", "reboot"),
    "poweroff": ("systemctl", "poweroff"),
    "suspend": ("systemctl", "suspend"),
}


def run(action: str, runner=subprocess.run) -> int:
    argv = ACTIONS.get(action)
    if argv is None:
        return 2
    return runner(list(argv), check=False).returncode
