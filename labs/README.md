# labs

Status: PARTIAL

Responsibility: Isolated practice labs and malware-analysis lab.

Dependencies: security, virtualization

Interfaces: `nightmare-ops lab ruleset|up|check` (Python package nightmare_modules; no graphical front end yet)

Tests: drop-all nftables ruleset validated with nft -c, netns plan, isolation check; dry run unless --apply (tests/modules)

Rules and limits: Malware-analysis lab isolated from the external network by default.

Known limits: The --apply path (ip netns) was NOT executed in the sandbox; only the plan and the checker logic with an injected runner were tested.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
