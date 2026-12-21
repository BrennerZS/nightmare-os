#!/usr/bin/env python3
"""Regenerate auth/airootfs/etc/sudoers.d/10-nightmare from identity/src/nightmare_identity/rbac.py."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "identity" / "src"))

from nightmare_identity.rbac import render_sudoers  # noqa: E402

target = ROOT / "auth" / "airootfs" / "etc" / "sudoers.d" / "10-nightmare"
target.write_text(render_sudoers(), encoding="utf-8")
print(f"wrote {target}")
