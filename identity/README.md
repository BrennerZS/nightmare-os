# identity

Status: PARTIAL

Responsibility: Accounts, roles, TOTP/FIDO2 MFA, sessions, audit log, policy, Owner Console, first access.

Dependencies: shadow-utils, openssl, PAM modules

Interfaces: `nightmare`, `nightmare-owner`

Tests: tests/identity

Rules and limits: No backdoors, no hidden accounts; the audit log is hash-chained.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
