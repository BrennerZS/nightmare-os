# forensics

Status: PARTIAL

Responsibility: Evidence handling and analysis.

Dependencies: security

Interfaces: `nightmare-ops forensics acquire|verify-log|verify-item` (Python package nightmare_modules; no graphical front end yet)

Tests: acquire copies read-only with source and copy hash, never overwrites, hash-chained custody log detects tampering (tests/modules)

Rules and limits: Read-only handling of evidence images.

Known limits: Works on files; imaging block devices and write blocking are not implemented. Tests ran on temporary files only.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
