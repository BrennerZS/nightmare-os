# boot

Status: PARTIAL

Responsibility: GRUB and syslinux menus, loopback.cfg for Ventoy, initramfs drop-in.

Dependencies: archiso, branding

Interfaces: grub.cfg, syslinux.cfg, mkinitcpio drop-in

Tests: tests/boot (real GRUB in QEMU, UEFI and BIOS), tests/integration

Rules and limits: Kernel boot, Plymouth and Ventoy are NOT verified (needs a real ISO).

Changes to this module are recorded in the repository history and in CHANGELOG.md.
