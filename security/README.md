# security

Status: PARTIAL

Responsibility: Offensive/defensive tool tiers for own labs and authorized assessments.

Dependencies: packages tier `security-core`, `security-heavy`

Interfaces: pacman packages from the official repositories and BlackArch

Tests: tests/build/test_packages.py

Rules and limits: No credential-theft tools built here, no sabotage, no clandestine access. Never test against external systems.

On-demand tiers: `nightmare-ops tools list|plan|install <tier>` (typed confirmation, disk-space check; tested with an injected pacman runner, never run against real pacman here).

Changes to this module are recorded in the repository history and in CHANGELOG.md.
