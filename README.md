# NIGHTMARE OS

BUILD FROM ZERO. ENGINEER EVERYTHING.

Advanced Operations Platform on Arch Linux with the BlackArch repository, built with Archiso as a live (LiveBoot) system. New, independent project. Version 0.1.0-dev: **phase 1 foundation**.

Honest status: the profile assembles and validates, the boot menus render in real GRUB (UEFI and BIOS), identity and MFA work in tests, and the build pipeline exists. **No ISO has been built yet** because the authoring environment could not reach the package mirrors. See `docs/AUDIT-REPORT.md`.

* Build: `docs/BUILD.md`. Tests: `docs/TESTING.md`. Architecture: `docs/ARCHITECTURE.md`.
* Dev edition first access: user `Secret`, password `Legion` (public; forced change; never use remotely).
* Size limit: ISO at most 5,000,000,000 bytes; the build fails above it.
* NIGHTMARE AI: PLANNED / NOT INSTALLED.
* Palette: #050505 #101010 #F5F5F5 #A6A6A6 #E32636 #9F1423 #FF781F #D95716.

Quick start: `make test-fast`, `make assemble`, then on an Arch host `sudo bash scripts/build.sh`.
