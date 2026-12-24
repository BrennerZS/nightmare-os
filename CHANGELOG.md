# Changelog

## 0.1.0-dev (unreleased)

Foundation: build tooling and size gate, profile assembler and validator, package tiers and evidence manifest, core/auth/boot layers, identity library and Owner Console, branding generator, GRUB/syslinux/Plymouth assets, build scripts, CI workflows, module READMEs, tests (see docs/TESTING.md).

Operational modules (PARTIAL): `nightmare-ops` with tools-on-demand, store, government registry, intelligence case notebook, forensics custody, passive industrial and GNSS analysers, SOC log analysis, isolated lab ruleset, gaming readiness; see tests/modules. Not exercised on a real image.

Sovereign branch: auditor and user roles; NIGHTMARE AI controlled execution core; shell window/workspace/wallpaper logic; authorization scope gate and hardening checks; developer profile checks; Identity Console data layer (CPF masked, reveal gated and audited); status documents (docs/PROJECT_STATUS.md and others). All tested offline only.

Owner Console and ambient desktop previews (shell/web), design system notes; both tested in headless Chromium.

Nightmare Shell web preview (shell/web/desktop.html) and ADR 0004.

Plasma desktop layer (tier `desktop-plasma`, `desktop/` layer, generated color scheme, Konsole profile, wallpaper, SDDM theme, dev-only login notice), ADR 0005 and docs/PLASMA.md. PARTIAL: not booted, size unmeasured. All tier package names verified against live core.db/extra.db/blackarch.db on 2026-12-24.

Command Seal restyle (0.6.0): institutional, government-grade desktop. Wallpaper replaced (night city -> graphite command seal with five-point star and service band), UI accents sobered to red/gray/white (orange left the interface chrome), fixed non-floating panel, playful KWin effects disabled, SDDM login restyled as a strict operator access card. Regenerated branding/dist plasma artifacts.

Fixed during development: scratch recovery codes with a leading zero were rejected by pam_google_authenticator (octal parsing); chgrp resolved group names on the host instead of the target root; pytest silently skipped tests/build; the validator flagged the individual-mode hash.
