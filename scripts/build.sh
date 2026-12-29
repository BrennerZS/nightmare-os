#!/usr/bin/env bash
# Build the NIGHTMARE OS ISO. Runs on an Arch Linux host (or the privileged archlinux container used
# by scripts/build-in-docker.sh and the CI workflow) with archiso installed and BlackArch configured.
#
# Order of work (any failing step stops the build):
#   1. assemble the archiso profile from the repository layers
#   2. verify every package exists in the configured repositories
#   3. run mkarchiso
#   4. enforce the 5,000,000,000 byte limit (the build FAILS above it; nothing is removed silently)
#   5. write the package/size report (Markdown + JSON) and checksums
#
# Environment: NM_EDITION (dev|production), NM_PRODUCTION_MODE (wizard|individual), NM_TIERS,
#              NM_WORKDIR, NM_OUTDIR, NM_SKIP_PACKAGE_CHECK=1 (only for dry runs), MKARCHISO (override).
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
nm=(python3 -I "$repo/scripts/nm.py")
workdir="${NM_WORKDIR:-$repo/build/work}"
outdir="${NM_OUTDIR:-$repo/build/out}"
mkarchiso="${MKARCHISO:-mkarchiso}"
edition="${NM_EDITION:-dev}"
date_tag="$(date -u +%Y%m%d)"

log() { printf '[build] %s\n' "$*"; }
die() { printf '[build] ERROR: %s\n' "$*" >&2; exit 1; }

if [[ ${1:-} == "--help" ]]; then sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 0; fi

command -v "$mkarchiso" >/dev/null 2>&1 || die "mkarchiso not found (install the 'archiso' package, or use scripts/build-in-docker.sh)"
[[ $EUID -eq 0 ]] || die "mkarchiso needs root"

mkdir -p "$outdir"
profile="$workdir/profile"
creds_args=()
if [[ ${NM_PRODUCTION_MODE:-wizard} == individual && $edition == production ]]; then
    creds_args=(--credentials-out "$outdir/nightmare-$date_tag.credentials.txt")
fi

log "1/5 assembling profile (edition=$edition)"
"${nm[@]}" assemble --out "$profile" --edition "$edition" --date "$date_tag" "${creds_args[@]}"

if [[ ${NM_SKIP_PACKAGE_CHECK:-0} != 1 ]]; then
    log "2/5 checking packages against the configured repositories"
    bash "$repo/scripts/verify-packages.sh" "$profile/packages.x86_64"
else
    log "2/5 package check SKIPPED (NM_SKIP_PACKAGE_CHECK=1): not a valid release build"
fi

log "3/5 mkarchiso"
rm -rf "$workdir/mkarchiso"
"$mkarchiso" -v -w "$workdir/mkarchiso" -o "$outdir" "$profile"

iso="$(find "$outdir" -maxdepth 1 -name 'nightmare-os-*.iso' -printf '%T@ %p\n' | sort -nr | head -n1 | cut -d' ' -f2-)"
[[ -n $iso ]] || die "mkarchiso produced no ISO in $outdir"

log "4/5 size gate on $iso"
"${nm[@]}" sizegate "$iso" || { rc=$?; die "size gate failed (exit $rc): the ISO is NOT acceptable"; }

log "5/5 report and checksums"
root="$workdir/mkarchiso/x86_64/airootfs"
[[ -d $root/var/lib/pacman/local ]] || die "no pacman database in $root: cannot write the package report"
repomap="$workdir/pacman-Sl.txt"
"${PACMAN:-pacman}" -Sl >"$repomap" 2>/dev/null || : >"$repomap"
"${nm[@]}" report --root "$root" --iso "$iso" --out-dir "$outdir" --repo-map "$repomap" --tiers "${NM_TIERS:-base,security-core,development-core,desktop-plasma}"
(cd "$outdir" && sha256sum "$(basename "$iso")" > "$(basename "$iso").sha256")
log "done: $iso"
