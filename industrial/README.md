# industrial

Status: PARTIAL

Responsibility: Industrial protocol analysis.

Dependencies: labs

Interfaces: `nightmare-ops industrial <pcap>` (Python package nightmare_modules; no graphical front end yet)

Tests: passive Modbus/TCP pcap analysis flags write function codes; source has no network or process imports, enforced by an AST test (tests/modules)

Rules and limits: Passive or simulated only; never writes commands to real PLCs. Reference: NIST SP 800-82, IEC 62443.

Known limits: Classic pcap, IPv4 over Ethernet only; pcapng and other protocols are not supported. Tested on synthetic captures, not on a real plant capture.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
