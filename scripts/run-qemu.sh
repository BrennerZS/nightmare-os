#!/usr/bin/env bash
# Boot an ISO in QEMU. Usage: run-qemu.sh <iso> [uefi|bios] [extra qemu args...]
# Uses KVM when /dev/kvm exists, otherwise slow software emulation. The VM gets no host disks.
set -euo pipefail

iso="${1:?usage: run-qemu.sh <iso> [uefi|bios]}"
mode="${2:-uefi}"
shift $(($# > 1 ? 2 : 1))
args=(-m 4096 -smp 2 -cdrom "$iso" -boot d -vga std -nic "user,model=virtio-net-pci")
[[ -e /dev/kvm ]] && args+=(-enable-kvm -cpu host)
if [[ $mode == uefi ]]; then
    code=/usr/share/OVMF/OVMF_CODE_4M.fd
    [[ -f $code ]] || code=/usr/share/edk2/x64/OVMF_CODE.4m.fd
    vars="$(mktemp)"; trap 'rm -f "$vars"' EXIT
    cp "$(dirname "$code")/$(basename "${code/CODE/VARS}")" "$vars"
    args+=(-drive "if=pflash,format=raw,readonly=on,file=$code" -drive "if=pflash,format=raw,file=$vars")
fi
exec qemu-system-x86_64 "${args[@]}" "$@"
