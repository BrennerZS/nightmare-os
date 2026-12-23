# System architecture

Base: Arch Linux with the official BlackArch repository, built with Archiso (see ARCHITECTURE.md and BLACKARCH-STRATEGY.md for the full description and decisions). The repository is a set of layers merged into one Archiso profile by `scripts/nm.py assemble`: core, auth, boot, branding, identity, modules, ai-future, shell, security, development.

Python services (standard library only) are installed under `/usr/lib/nightmare/python`: `nightmare_identity` (accounts, MFA, audit, RBAC), `nightmare_modules` (operational modules), `nightmare_ai` (controlled tool execution), `nightmare_shell` (window and wallpaper logic), `nightmare_security`, `nightmare_dev`. Launchers run with `python3 -I`.

Editions map to package tiers in `packages/tiers`: CORE = base, DEVELOPER = development-core and development-extended, SECURITY = security-core and security-heavy, ENTERPRISE = to be defined. Heavy tiers are installed on demand with `nightmare-ops tools`.

Data flow rule: nothing privileged is reached except through the Owner Console (MFA, typed confirmation, audit) or the NIGHTMARE AI executor (validated parameters, role, confirmation, audit).
