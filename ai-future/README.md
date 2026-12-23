# ai-future

Status: PARTIAL

Responsibility: NIGHTMARE AI, phase 2.

Dependencies: all

Interfaces: `nightmare-ai tools|ask|run|memory|audit-verify`; package `nightmare_ai`

Tests: tests/sovereign: reserved tool names, injection-proof parameter validation, role and confirmation gates, timeout, hash-chained audit, private user memory

Rules and limits: no model is installed and none may be added without the controlled tool layer. Every action goes through the registry: validated parameters, role check, human confirmation for changes, timeout, audit. No free-form shell; names starting with shell., security.disable, audit.disable, audit.clear or policy.weaken cannot be registered.

Known limits: NIGHTMARE AI - PLANNED / NOT INSTALLED as a model: no model, no cloud provider, no voice, no planner, no desktop integration. Only the controlled execution layer exists. Offline intents cover two read-only commands.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
