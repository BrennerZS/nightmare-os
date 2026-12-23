# gnss

Status: PARTIAL

Responsibility: GNSS reception and analysis.

Dependencies: labs

Interfaces: `nightmare-ops gnss <nmea-file>` (Python package nightmare_modules; no graphical front end yet)

Tests: receive-only NMEA 0183: checksum validation, GGA fixes, jump and time-regression indications; no transmit code (tests/modules)

Rules and limits: No jamming, no spoofing, no clandestine tracking.

Known limits: Reads files only; no serial device handling. Anomalies are indications, not proof of interference. Tested on synthetic sentences.

Changes to this module are recorded in the repository history and in CHANGELOG.md.
