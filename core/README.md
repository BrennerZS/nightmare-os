# core

Status: PARTIAL

Responsibility: Base system layer: pacman.conf, image finalizer, hardening drop-ins, services, nightmare-persist.

Dependencies: archiso, packages tier `base`

Interfaces: `image-finalize` (build-time pacman hook), `nightmare-persist`

Tests: tests/integration, tests/build/test_persist.py

Rules and limits: Only files NOT owned by packages live in airootfs; package-owned files are patched by the finalizer.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
