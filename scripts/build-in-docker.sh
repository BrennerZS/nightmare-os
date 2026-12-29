#!/usr/bin/env bash
# Build the ISO inside a privileged archlinux container (for hosts that are not Arch).
# mkarchiso needs loop devices and mounts, hence --privileged. UNTESTED in the authoring sandbox
# (no Docker daemon there): validate it on your own machine or through the GitHub Actions workflow.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
command -v docker >/dev/null 2>&1 || { echo "docker not found" >&2; exit 1; }
exec docker run --rm --privileged \
    -v "$repo:/work" -w /work \
    -e NM_EDITION -e NM_PRODUCTION_MODE -e NM_TIERS \
    archlinux:latest bash -euo pipefail -c '
        pacman -Syu --noconfirm archiso python git base-devel libarchive gnupg curl grub
        # Steam and the 32-bit libraries live in [multilib], which the container image leaves disabled.
        grep -q "^\[multilib\]" /etc/pacman.conf || printf "\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n" >>/etc/pacman.conf
        bash scripts/setup-blackarch-host.sh
        pacman -Syy --noconfirm
        bash scripts/build.sh
    '
