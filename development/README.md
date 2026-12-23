# development

Status: PARTIAL

Responsibility: Developer toolchains.

Dependencies: packages tiers `development-core`, `development-extended`

Interfaces: tier development-core in the ISO; `nightmare-ops dev <profile>` (package `nightmare_dev`)

Tests: tests/sovereign: profile check with an injected which()

Rules and limits: Extended toolchains are installed on demand.

On-demand tiers: `nightmare-ops tools list|plan|install <tier>` (typed confirmation, disk-space check; tested with an injected pacman runner, never run against real pacman here).

Known limits: Reports missing commands and Arch package names; it does not install anything itself (use `nightmare-ops tools install`). Package names unverified against real repositories.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
