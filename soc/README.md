# soc

Status: PARTIAL

Responsibility: Security operations views.

Dependencies: security

Interfaces: `nightmare-ops soc <auth.log>` (Python package nightmare_modules; no graphical front end yet)

Tests: sshd failed-login analysis per address, success after failures; a missing file yields an error, never invented events (tests/modules)

Rules and limits: Real data only; no fictional events.

Known limits: Only the sshd text log format is parsed. No journal reader, no alert transport.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
