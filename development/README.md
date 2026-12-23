# development

Status: PARTIAL

Responsibility: Developer toolchains.

Dependencies: packages tiers `development-core`, `development-extended`

Interfaces: pacman packages

Tests: tests/build/test_packages.py

Rules and limits: Extended toolchains are installed on demand.

On-demand tiers: `nightmare-ops tools list|plan|install <tier>` (typed confirmation, disk-space check; tested with an injected pacman runner, never run against real pacman here).

Changes to this module are recorded in the repository history and in CHANGELOG.md.
