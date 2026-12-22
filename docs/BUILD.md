# Building the ISO

## Requirements

An Arch Linux host (or the privileged `archlinux` container used by `scripts/build-in-docker.sh`), root, about 20 GiB free, and network access to the Arch and BlackArch mirrors.

## Steps

1. `bash scripts/setup-blackarch-host.sh` adds the BlackArch repository. It verifies the keyring signature against the pinned primary-key fingerprints in `config/blackarch-signers.txt` and refuses any other signer.
2. `pacman -Syy`.
3. `bash scripts/build.sh` with optional `NM_EDITION=dev|production`, `NM_PRODUCTION_MODE=wizard|individual`, `NM_TIERS=base,security-core,...`.

`build.sh` stops at the first failing step: profile assembly and validation, package existence check, `mkarchiso`, the size gate, the package report and checksums.

## Editions

* `dev` (default): ships the public temporary account **Secret / Legion**. The login banner shows it. The account has no administrative rights until its password has really been changed. The credentials are public: never use them for remote authentication or as production credentials. SSH is disabled and `DenyUsers Secret` is set.
* `production`, mode `wizard`: no default account; a first-boot wizard on tty1 creates the owner.
* `production`, mode `individual`: the build generates a random temporary password. It is written to `<out>.credentials.txt` (mode 0600) outside the image and must be changed at first login.

In a live boot without persistence a changed password is lost at reboot. Optional encrypted persistence is created by the user with `nightmare-persist` (see `docs/PERSISTENCE.md`).

## Size limit

The ISO must be at most **5,000,000,000 bytes**. The build fails with exit code 3 (over the limit), 4 or 5 (file problems) above it; the limit may be lowered through `NM_MAX_BYTES` but never raised. Nothing is removed silently: heavy tools live in tiers that are installed on demand. After a build, `nightmare-os-*.md` and `.json` list every package with its size and repository.

## Status of this document

The pipeline was tested with fakes. **No real ISO has been built yet**; the first real run (locally or through `.github/workflows/build-iso.yml`) will show what still needs fixing.
