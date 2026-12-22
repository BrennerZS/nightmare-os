
#!/usr/bin/env bash
# Prepare an Arch Linux build host to use the BlackArch repository.
#
# Fetch the repository database, locate blackarch-keyring, verify its detached
# signature against pinned primary-key fingerprints, trust the verified signer
# in pacman, install the keyring, and configure the BlackArch repository.
#
# Nothing is trusted unless the signature is valid AND the signer's primary
# fingerprint is pinned.
#
# Usage (root, Arch Linux only): setup-blackarch-host.sh [--dry-run]
# Test hooks: GPG, CURL, BSDTAR, PACMAN_CONF, MIRRORLIST_DIR,
# KEYRING_DIR_OVERRIDE, NM_BLACKARCH_URL.

set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
signers_file="${NM_SIGNERS_FILE:-$repo/config/blackarch-signers.txt}"
base_url="${NM_BLACKARCH_URL:-https://blackarch.org}"
arch="x86_64"

gpg_bin="${GPG:-gpg}"
curl_bin="${CURL:-curl}"
bsdtar_bin="${BSDTAR:-bsdtar}"
pacman_conf="${PACMAN_CONF:-/etc/pacman.conf}"
mirror_dir="${MIRRORLIST_DIR:-/etc/pacman.d}"

dry_run=0
[[ ${1:-} == "--dry-run" ]] && dry_run=1

log() {
    printf '[blackarch-setup] %s\n' "$*"
}

die() {
    printf '[blackarch-setup] ERROR: %s\n' "$*" >&2
    exit 1
}

pinned_signers() {
    grep -E '^[0-9A-Fa-f]{40}$' "$signers_file" | tr 'a-f' 'A-F'
}

# Succeeds only for a fingerprint that appears as a complete line
# in the pinned signer list.
is_pinned() {
    pinned_signers | grep -qx -- "${1^^}"
}

# Read GPG status output and print the primary fingerprint
# from a VALIDSIG record.
signer_from_status() {
    awk '$2 == "VALIDSIG" { print $NF; exit }'
}

[[ -s "$signers_file" ]] ||
    die "no pinned signers in $signers_file"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

cd "$tmp"

if ((dry_run)); then
    log "dry run: would fetch from $base_url and verify against $(pinned_signers | wc -l) pinned signers"
    exit 0
fi

[[ $EUID -eq 0 ]] ||
    die "run as root"

db_url="$base_url/blackarch/blackarch/os/$arch"

"$curl_bin" -sfL -O "$db_url/blackarch.db" ||
    die "cannot fetch the repository database from $db_url"

pkg="$(
    "$bsdtar_bin" -xOf blackarch.db 'blackarch-keyring-*/desc' 2>/dev/null |
        awk '/^%FILENAME%$/ { getline; print; exit }'
)"

[[ "$pkg" =~ ^blackarch-keyring-[A-Za-z0-9._+-]+\.pkg\.tar\.(zst|xz)$ ]] ||
    die "unexpected keyring file name: '$pkg'"

"$curl_bin" -sfL -O "$db_url/$pkg" ||
    die "cannot fetch $pkg"

"$curl_bin" -sfL -O "$db_url/$pkg.sig" ||
    die "cannot fetch $pkg.sig"

# Use an isolated GPG home for signature verification.
export GNUPGHOME="$tmp/gnupg"
mkdir -m 700 "$GNUPGHOME"

# Fetch only the pinned signer keys.
while read -r fpr; do
    [[ -n "$fpr" ]] || continue

    for ks in hkps://keyserver.ubuntu.com:443 hkps://pgp.mit.edu; do
        "$gpg_bin" --keyserver "$ks" --recv-keys "$fpr" >/dev/null 2>&1 &&
            break
    done
done < <(pinned_signers)

# Verify the package signature.
status="$(
    "$gpg_bin" --status-fd 1 --verify "$pkg.sig" "$pkg" 2>/dev/null ||
        true
)"

signer="$(signer_from_status <<<"$status")"

[[ -n "$signer" ]] ||
    die "keyring signature is invalid or the signing key could not be fetched"

# Refuse any signer not explicitly pinned in the repository.
is_pinned "$signer" ||
    die "keyring signed by $signer, which is NOT in $signers_file: refusing to continue"

log "keyring signature valid, signer $signer is pinned"

# Export the exact verified signer key from the isolated GPG keyring.
signer_key="$tmp/blackarch-signing-key.gpg"

"$gpg_bin" --export "$signer" > "$signer_key"

[[ -s "$signer_key" ]] ||
    die "could not export verified signer key"

# Add the verified signer to pacman's trust database.
# This is done only after successful signature and pin validation.
pacman-key --add "$signer_key" ||
    die "could not add the verified BlackArch signing key to pacman"

pacman-key --lsign-key "$signer" ||
    die "could not locally sign the verified BlackArch signing key"

log "verified BlackArch signing key trusted by pacman"

# Install the keyring after pacman trusts its verified signer.
pacman -U --noconfirm "$pkg" ||
    die "failed to install the BlackArch keyring package"

# Populate the BlackArch keyring.
pacman-key --populate blackarch ||
    die "failed to populate the BlackArch keyring"

# Download the official BlackArch mirror list.
mkdir -p "$mirror_dir"

curl_out="$mirror_dir/blackarch-mirrorlist"

"$curl_bin" -sfL "$base_url/blackarch-mirrorlist" -o "$curl_out" ||
    die "cannot fetch the mirror list"

# Add the repository configuration only if it is not already present.
if ! grep -q '^\[blackarch\]' "$pacman_conf"; then
    printf '\n[blackarch]\nInclude = %s\n' "$curl_out" >> "$pacman_conf"
fi

log "done. Run: pacman -Syy"
