# Changelog

## 0.1.0-dev (unreleased)

Foundation: build tooling and size gate, profile assembler and validator, package tiers and evidence manifest, core/auth/boot layers, identity library and Owner Console, branding generator, GRUB/syslinux/Plymouth assets, build scripts, CI workflows, module READMEs, tests (see docs/TESTING.md).

Fixed during development: scratch recovery codes with a leading zero were rejected by pam_google_authenticator (octal parsing); chgrp resolved group names on the host instead of the target root; pytest silently skipped tests/build; the validator flagged the individual-mode hash.
