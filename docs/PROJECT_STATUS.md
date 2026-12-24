# Project status

Updated 2026-12-23 on branch `sovereign`. Tests: 390 passed offline. Real ISO: never built. Nothing below is rated "good" without a test named next to it.

| Phase | State | Evidence |
| --- | --- | --- |
| 1 Repository audit | Done | docs/PHASE1-AUDIT.md |
| 2 Foundation | Partly done: roles auditor and user added, permissions and package tiers tested; real build, edition mapping and package verification pending | tests/identity, tests/build |
| 3 Desktop | Web preview of the shell (panel, launcher, windows with drag, resize, snap, workspaces, notifications, settings, terminal and files simulated in memory, widgets, ambient wallpaper) plus tested logic package; no compositor, no native apps; architecture proposed in ADR 0004 | tests/sovereign/test_desktop_page.py |
| 3 Desktop (Plasma) | Plasma tier plus Nightmare theming layer (look-and-feel, color scheme, Konsole profile, wallpaper, SDDM theme, skel defaults, Owner Console launcher); checked as text and data in tests/sovereign/test_plasma_layer.py; never loaded by Plasma, never booted; package names unverified; ISO size unmeasured; ADR 0005, docs/PLASMA.md | tests/sovereign/test_plasma_layer.py |
| 4 Security | Scope gate and hardening checks; passive industrial and GNSS analysers; SOC log analysis; lab ruleset | tests/modules, tests/sovereign |
| 5 Identity (console UI) | Owner Console preview in HTML: boot, login with dev notice, forced password change, MFA step, 13 sections, typed-phrase plus MFA confirmation; authentication simulated | tests/sovereign/test_console_page.py (real browser) |
| 5 Identity | Owner Console, RBAC with 7 roles, MFA, audit chain exist; Identity Console data layer exists (`directory.py`: CPF check digits, masking, legal basis, reveal permission, audit, retention, masked export; tests/identity/test_directory.py); no CLI or screen yet, and the user records are not connected to real accounts | tests/identity |
| 6 NIGHTMARE core | Controlled execution layer, audit, memory; no model, no voice, no planner | tests/sovereign |
| 7 Enterprise | Not started (dashboard, updates, backups, sessions views) | none |
| 8 Performance | Not started; no measurement exists | none |
| 9 Integration | Not started; depends on a bootable image | none |
| 10 Release | Not started | none |

Known limitations: see docs/AUDIT-REPORT.md and each module README. Next milestone: first real build on GitHub Actions.
