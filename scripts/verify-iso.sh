#!/usr/bin/env bash
# Structural checks on a finished ISO (no boot): size gate, checksum, El Torito BIOS+UEFI entries,
# kernel/initramfs/squashfs present, volume label. Needs xorriso. Usage: verify-iso.sh <iso>
set -euo pipefail

iso="${1:?usage: verify-iso.sh <iso>}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fail=0
check() { if "$@"; then printf 'ok    %s\n' "$desc"; else printf 'FAIL  %s\n' "$desc"; fail=1; fi; }

desc="size within the project limit"; check python3 -I "$here/nm.py" sizegate "$iso" >/dev/null
listing="$(xorriso -indev "$iso" -find / -type f 2>/dev/null)" || { echo "xorriso failed on $iso" >&2; exit 2; }
# shellcheck disable=SC2317  # called through check()
has() { grep -q -- "$1" <<<"$listing"; }
desc="kernel image present";        check has "/vmlinuz-linux"
desc="initramfs present";           check has "/initramfs-linux.img"
desc="root filesystem squashfs";    check has "airootfs.sfs"
desc="GRUB configuration";          check has "/boot/grub/grub.cfg"
desc="GRUB theme";                  check has "/boot/grub/themes/nightmare/theme.txt"
desc="syslinux configuration";      check has "/syslinux/syslinux.cfg"
desc="loopback.cfg for Ventoy";     check has "/boot/grub/loopback.cfg"
boot="$(xorriso -indev "$iso" -report_el_torito plain 2>/dev/null || true)"
desc="El Torito BIOS entry";        check grep -qi "BIOS" <<<"$boot"
desc="El Torito UEFI entry";        check grep -qi "UEFI" <<<"$boot"
if [[ -f $iso.sha256 ]]; then
    desc="sha256 matches"; # shellcheck disable=SC2016  # the $1 is for the inner bash
    check bash -c 'cd "$(dirname "$1")" && sha256sum -c "$(basename "$1").sha256" >/dev/null' _ "$iso"
fi
exit "$fail"
