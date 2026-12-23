# gaming

Status: PARTIAL

Responsibility: Optional gaming layer.

Dependencies: store

Interfaces: `nightmare-ops gaming` (Python package nightmare_modules; no graphical front end yet)

Tests: observed readiness checks (Vulkan runtime, steam, gamemode, lib32-mesa availability) with an explicit no-guarantee note (tests/modules, injected runner)

Rules and limits: No universal-compatibility promise; no commercial games without a licence.

Known limits: Needs a running image to report real values; the checks themselves ran only against fake command output.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
