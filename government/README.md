# government

Status: PARTIAL

Responsibility: Public-source government data tools.

Dependencies: networking, store

Interfaces: `nightmare-ops gov list|add|fetch` (Python package nightmare_modules; no graphical front end yet)

Tests: gov registry: provenance required, https only, no credentials in URL, sha256 + retrieval time + terms stored (tests/modules)

Rules and limits: Public sources only; every source recorded with provenance, date and terms. No restricted databases, classified data or private credentials.

Known limits: Fetch path tested with an injected fetcher only; no real network fetch was run. No data sources are bundled: the user registers each source.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
