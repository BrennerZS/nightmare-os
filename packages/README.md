# packages

Status: PARTIAL

Responsibility: Package tiers, mandatory and forbidden lists, evidence manifest.

Dependencies: BlackArch repository

Interfaces: `nm.py compose|check-packages|check-drift`

Tests: tests/build/test_packages.py, test_evidence.py

Rules and limits: Heavy tools are installable on demand, never silently removed to fit the size limit.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
