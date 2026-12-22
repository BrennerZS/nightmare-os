# Architecture

The repository is a set of layers merged by `scripts/lib/nightmare_build/profile.py` into a standard archiso profile:

`core`, `auth`, `boot`, `branding/dist`, `identity` (each with `airootfs/`, optional `grub/`, `syslinux/`, `permissions.txt`) plus generated files (`profiledef.sh`, `packages.x86_64`, `/etc/passwd`, `/etc/shadow`, `build-info.json`, `first-access.json`). Two layers providing the same file is an error.

Rule: airootfs contains only files that no package owns. Files owned by packages (pacman.conf, locale.gen, os-release, PAM files, skel) are patched by `core/airootfs/usr/lib/nightmare/image-finalize`, a pacman PostTransaction hook that exists only at build time and deletes itself.

Boot chain: GRUB (UEFI) or syslinux (BIOS) -> kernel and initramfs (with Plymouth) -> Plymouth -> getty with the Nightmare banner -> login (PAM with MFA) -> shell. Module directories at the repository root follow the same pattern: README with status, tests, documented limits (`MODULES` in `identity/src/nightmare_identity/modules.py` is checked against them).

Languages: code and identifiers in English; reports for the owner in Portuguese.
