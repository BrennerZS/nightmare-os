# Testing

Run `make test-fast` (about 15 s) or `make test` (adds two real-GRUB boots in QEMU, about 30 s more). `make lint` runs shellcheck and `bash -n`.

| Area | Where | What is real, what is simulated |
| --- | --- | --- |
| Size gate, config, package tiers, reports, profile assembler and validator | `tests/build` | Real code on real repository files; pacman is faked |
| Build and verify scripts | `tests/build/test_scripts.py` | Real scripts; `mkarchiso`, `pacman`, `curl`, `gpg` are fakes |
| TOTP, audit log, policy, RBAC, accounts, sessions, first access, CLI | `tests/identity` | Real shadow-utils (`useradd --root` in a temporary root), real code |
| pam_google_authenticator compatibility | `tests/identity/test_pam_compat.py` | Real PAM module through `pamtester` |
| Operational modules (tools, store, government, intelligence, forensics, industrial, GNSS, SOC, labs, gaming) | `tests/modules` | Synthetic pcap/NMEA/log inputs, injected command runners, `nft -c`; no real network, pacman or devices |
| pam-apply | `tests/auth` | Real script on fixtures that imitate Arch pambase (fixtures written from memory) |
| Real repository assembled for each edition | `tests/integration` | Real; also runs `nft -c`, `grub-script-check`, `shellcheck` |
| Branding | `tests/boot/test_branding.py` | Palette purity, WCAG contrast, committed output equals generator output |
| GRUB in a VM | `tests/boot` (`qemu` marker) | **Real GRUB, UEFI (OVMF) and BIOS, our grub.cfg and theme, no kernel** |

Not tested anywhere yet: booting the Linux kernel from the ISO, Plymouth on real graphics, Ventoy, the PAM stack of the 2026 pambase, FIDO2 with hardware, the real package list against the real repositories, the real ISO size.
