# Building the ISO

## Requirements

An Arch Linux host (or the privileged `archlinux` container used by `scripts/build-in-docker.sh`), root, about 20 GiB free, and network access to the Arch and BlackArch mirrors.

## Steps

1. `bash scripts/setup-blackarch-host.sh` adds the BlackArch repository. It verifies the keyring signature against the pinned primary-key fingerprints in `config/blackarch-signers.txt` and refuses any other signer.
2. `pacman -Syy`.
3. `bash scripts/build.sh` with optional `NM_EDITION=dev|production`, `NM_PRODUCTION_MODE=wizard|individual`, `NM_TIERS=base,security-core,...`.

`build.sh` stops at the first failing step: profile assembly and validation, package existence check, `mkarchiso`, the size gate, the package report and checksums.

## Default tiers and the desktop

The default tiers are `base,security-core,development-core,desktop-plasma`. The last one installs KDE Plasma from the Arch repositories with the Nightmare theming layer (docs/PLASMA.md). Its size is not measured: the size gate decides. To build without a desktop, set `NM_TIERS=base,security-core,development-core`; the image then boots to a text console.

## How to compile (owner)

Option A, GitHub Actions: push the repository to a private GitHub repository and run the `build-iso` workflow. Download the ISO, the package report and the checksums from the run artifacts. Send the log if a step fails.

Option B, local Arch host as root: `scripts/setup-blackarch-host.sh`, `pacman -Syy`, `scripts/verify-packages.sh` (checks every package name with `pacman -Si`; fix the tier files if it reports missing names), then `scripts/build.sh`.

Neither route has been executed yet. Expect to fix package names on the first run.

## Editions

* `dev` (default): ships the public temporary account **Secret / Legion**. The login banner shows it. The account has no administrative rights until its password has really been changed. The credentials are public: never use them for remote authentication or as production credentials. SSH is disabled and `DenyUsers Secret` is set.
* `production`, mode `wizard`: no default account; a first-boot wizard on tty1 creates the owner.
* `production`, mode `individual`: the build generates a random temporary password. It is written to `<out>.credentials.txt` (mode 0600) outside the image and must be changed at first login.

In a live boot without persistence a changed password is lost at reboot. Optional encrypted persistence is created by the user with `nightmare-persist` (see `docs/PERSISTENCE.md`).

## Size limit

The ISO must be at most **5,000,000,000 bytes**. The build fails with exit code 3 (over the limit), 4 or 5 (file problems) above it; the limit may be lowered through `NM_MAX_BYTES` but never raised. Nothing is removed silently: heavy tools live in tiers that are installed on demand. After a build, `nightmare-os-*.md` and `.json` list every package with its size and repository.

## Status of this document

The pipeline was tested with fakes. **No real ISO has been built yet**; the first real run (locally or through `.github/workflows/build-iso.yml`) will show what still needs fixing.

## First measured build (GitHub Actions, 2026-12-24)

Dev edition with tiers `base,security-core,development-core,desktop-plasma`: 151 packages found, mkarchiso finished, the ISO is 2,243,493,888 bytes (2.09 GiB), the size gate passed with a 2.57 GiB margin, and `scripts/verify-iso.sh` passed its structural checks (kernel, initramfs, squashfs, GRUB, syslinux, El Torito BIOS and UEFI, checksum). Not booted yet.

If the Actions artifact quota is full, run the workflow with `release=true`. The ISO is then attached to a prerelease in parts of 1900 MiB. Join them with `cat nightmare-os-*.iso.part-* > nightmare-os.iso` and compare the checksum with the `.sha256` file.
