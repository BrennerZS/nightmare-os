#!/usr/bin/env bash
# Verify that every package of a package list exists in the repositories pacman is configured with.
# Usage: verify-packages.sh <packages.x86_64>      (PACMAN=... overrides the pacman binary, for tests)
set -euo pipefail

list="${1:?usage: verify-packages.sh <package list>}"
pacman_bin="${PACMAN:-pacman}"
[[ -f $list ]] || { echo "no such file: $list" >&2; exit 2; }

missing=()
count=0
while IFS= read -r line; do
    name="${line%%#*}"
    name="${name//[[:space:]]/}"
    [[ -n $name ]] || continue
    count=$((count + 1))
    if ! "$pacman_bin" -Si -- "$name" >/dev/null 2>&1; then
        missing+=("$name")
    fi
done <"$list"

if ((${#missing[@]})); then
    printf 'missing from the configured repositories (%d of %d):\n' "${#missing[@]}" "$count" >&2
    printf '  %s\n' "${missing[@]}" >&2
    exit 1
fi
printf 'all %d packages found\n' "$count"
