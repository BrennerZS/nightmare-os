#!/usr/bin/env bash
# Compare package evidence in packages/manifest.json with a local clone of BlackArch/blackarch.
# Usage: check-blackarch-drift.sh <path-to-clone>   (network access is the caller's business)
set -euo pipefail
clone="${1:?usage: check-blackarch-drift.sh <path to a clone of BlackArch/blackarch>}"
exec python3 -I "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/nm.py" check-drift --blackarch "$clone"
