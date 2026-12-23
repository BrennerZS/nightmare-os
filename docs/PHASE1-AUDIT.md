# Phase 1 audit (Project Sovereign brief)

Date: 2026-12-23. Branch: `sovereign` (main is preserved). Scope: what exists, how good it is, what the new brief changes.

## Inventory

Tracked files per top directory: core 23, branding 23, tests 22, scripts 21, identity 19, docs 17, modules 16, auth 9, packages 9, boot 6, config 2, and one README each in the module directories shell, security, development, store, government, intelligence, forensics, industrial, labs, gnss, soc, gaming, ai-future, profiles. About 4,850 lines of Python outside tests and 3,200 inside tests. The only empty directory was `profiles/nightmare`, an untracked leftover from an assemble run; it was removed. No `.gitkeep` files are needed.

## Classification

| Area | Class | Basis |
| --- | --- | --- |
| scripts/lib/nightmare_build, scripts/*.sh | Functional but incomplete | Tested offline; real mkarchiso/pacman path never run |
| core, auth, boot layers | Functional but incomplete | Validated by tests and real GRUB in QEMU; no kernel boot |
| identity library and Owner Console | Functional but incomplete | 100+ tests, real PAM module; FIDO2 only with a fake tool |
| branding | Functional but incomplete | GRUB and syslinux checked; Plymouth never loaded |
| modules package (nightmare-ops) | Functional but incomplete | Offline tests with synthetic input only |
| packages tiers | Functional but incomplete | 29 of 63 names unverified against real repositories |
| CI workflows | Experimental | Never executed |
| shell (graphical) | Missing implementation | Only a text-mode environment exists |
| ai-future | Placeholder | Status text only |
| security, development READMEs | Placeholder for the new module list | See below |

Nothing is classified Broken or Deprecated: the suite is green (336 passed) and lint is clean.

## How the new brief changes earlier decisions

1. **NIGHTMARE AI.** The first brief deferred AI to phase 2 and said to install nothing. The new brief makes it an official component. Decision: the newer brief wins, but the safety order is kept. The AI is built as a controlled tool-execution service first (tool registry, permission manager, audit log), with no model bundled and no network provider enabled by default. Until it exists the status line stays "NIGHTMARE AI - PLANNED / NOT INSTALLED".
2. **Size.** The first brief sets a hard 5,000,000,000 byte ceiling that fails the build. The new brief proposes a 2-3 GB goal. Decision: keep the 5 GB hard gate, treat 2-3 GB as an unmeasured goal.
3. **Demo data.** The new brief allows clearly labelled sample data; the first forbids fictional SOC events. Decision: real data paths never contain samples; a demo screen may show sample data only when marked "SAMPLE DATA" in the interface, and tests assert that marker.
4. **Editions.** CORE, DEVELOPER, SECURITY, ENTERPRISE map onto the existing tiers and the build config; the mapping is Phase 2 work.
5. **Roles.** The brief lists OWNER, ADMIN, OPERATOR, ANALYST, AUDITOR, USER, PENDING. The code has owner, admin, operator, analyst and pending. AUDITOR and USER are missing (Phase 5).
6. **Independence.** Unchanged: nothing is taken from any earlier distribution project (see docs/INDEPENDENCE.md).

## Gaps against the new brief

Not started: desktop compositor integration and Nightmare Shell, window management, wallpaper engine, AI core services, Identity Console with CPF handling, enterprise console sections (dashboard, backups, updates), RECON/AUDIT/REDLAB/DEFENSE module split, MAC framework evaluation, performance measurements, the required status documents (PROJECT_STATUS.md, SYSTEM_ARCHITECTURE.md, MODULES.md, NIGHTMARE_AI.md).

Partly present: forensics custody, labs isolation, SOC log analysis, store, signed-package flow through pacman, audit log, RBAC, MFA.

## Risks to state plainly

- No real ISO has ever been built. Every later phase depends on the first real build.
- A desktop shell cannot be verified in this sandbox without a display server and compositor; screenshots would need a headless compositor run here, which has not been attempted.
- No performance number (RAM, boot time, ISO size) exists. All targets are goals.

## Proposed next milestone

Phase 2: run the real build on GitHub Actions, fix what it reveals, add the AUDITOR and USER roles, map editions to tiers, write the required status documents. Phase 3 starts after a bootable image exists.
