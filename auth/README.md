# auth

Status: PARTIAL

Responsibility: PAM configuration, sudoers, sysusers/tmpfiles, password quality.

Dependencies: identity, pambase

Interfaces: `pam-apply`, `pam-session-hook`

Tests: tests/auth

Rules and limits: PAM anchors are matched against fixtures written from memory of Arch pambase: UNVERIFIED against the 2026 package.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
