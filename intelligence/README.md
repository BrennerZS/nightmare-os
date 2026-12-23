# intelligence

Status: PARTIAL

Responsibility: Open-source investigation workflows.

Dependencies: government, forensics

Interfaces: `nightmare-ops intel add|review|export|show` (Python package nightmare_modules; no graphical front end yet)

Tests: case notebook: only allowed finding kinds, source required, tracking/biometric/address/guilt wording refused, export blocked until a different person reviews (tests/modules)

Rules and limits: No clandestine tracking, no biometric recognition of individuals, no private address discovery, no automatic attribution of guilt. Human review required.

Known limits: The wording filter is a keyword guard, not a classifier; human review is the real control.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
