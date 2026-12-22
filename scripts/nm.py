#!/usr/bin/env python3
"""Launcher for the Nightmare OS build tooling.

Run with isolated mode so that nothing in the current directory can shadow the standard
library:  python3 -I scripts/nm.py <command>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

from nightmare_build.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
