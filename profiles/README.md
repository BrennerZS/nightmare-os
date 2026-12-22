# profiles

Status: PARTIAL

Responsibility: Edition and tier selection (dev, production/wizard, production/individual).

Dependencies: config/nightmare.conf, packages/tiers

Interfaces: `scripts/nm.py assemble --edition ... --tiers ...`

Tests: tests/build/test_profile.py, tests/integration/test_real_repo.py

Rules and limits: Production editions ship no default credentials; the dev edition is the only one with the public temporary account.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
