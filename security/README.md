# security

Status: PARTIAL

Responsibility: Offensive/defensive tool tiers for own labs and authorized assessments.

Dependencies: packages tier `security-core`, `security-heavy`

Interfaces: tier security-core in the ISO; `nightmare-ops sec scope-check|harden` (package `nightmare_security`)

Tests: tests/sovereign: scope enforcement (listed IPs only, expiry, no broad ranges, authorization record required), hardening checks on temporary config trees

Rules and limits: No credential-theft tools built here, no sabotage, no clandestine access. Never test against external systems.

On-demand tiers: `nightmare-ops tools list|plan|install <tier>` (typed confirmation, disk-space check; tested with an injected pacman runner, never run against real pacman here).

Known limits: No scanner, no RECON/AUDIT/REDLAB/DEFENSE front ends. The scope check is a gate for future tools; no tool calls it yet. Hardening covers a handful of sshd, sysctl and shadow checks.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
