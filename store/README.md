# store

Status: PARTIAL

Responsibility: On-demand installation catalogue.

Dependencies: packages

Interfaces: `nightmare-ops store search|info` (Python package nightmare_modules; no graphical front end yet)

Tests: catalogue built only from `pacman -Sl`; empty repositories give an explanation, not entries (tests/modules, injected runner)

Rules and limits: No fictitious catalogue: entries only for packages that exist in the configured repositories.

Known limits: Not run against real pacman databases. Package installation goes through `nightmare-ops tools`.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
