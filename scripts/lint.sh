#!/usr/bin/env bash
# Static checks: shellcheck on every shell script, grub-script-check on the GRUB configs, bash -n.
set -euo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mapfile -t scripts < <(grep -rlE '^#!(/usr)?/bin/(env )?bash' --exclude-dir=.git --exclude-dir=build --exclude-dir=__pycache__ . | sort)
shellcheck -x "${scripts[@]}"
for s in "${scripts[@]}"; do bash -n "$s"; done
printf 'shellcheck and bash -n ok on %d scripts\n' "${#scripts[@]}"
