# shell

Status: PARTIAL

Responsibility: Text-mode environment today (prompt, banner, Owner Console). The graphical Nightmare Shell is PLANNED.

Dependencies: core, branding

Interfaces: text-mode environment in core/; Python logic package `nightmare_shell` (windows.py, wallpaper.py) for the future graphical shell

Tests: text-mode: tests/identity and tests/integration; logic: tests/sovereign (snap geometry, workspaces, focus, groups, motion settings, wallpaper import by content)

Rules and limits: No KDE Plasma. See docs/adr for the compositor decision.

Known limits: No compositor, no rendering, no launcher or taskbar exist. The logic has never driven a real window. Wallpaper animation, parallax and GPU/memory measurement are not implemented.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
