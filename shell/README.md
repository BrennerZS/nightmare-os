# shell

Status: PARTIAL

Responsibility: Text-mode environment today (prompt, banner, Owner Console). The graphical Nightmare Shell is PLANNED.

Dependencies: core, branding

Interfaces: Shell environment files; future: Wayland compositor with layer-shell

Tests: tests/identity/test_cli.py (banner)

Rules and limits: No KDE Plasma. See docs/adr for the compositor decision.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
