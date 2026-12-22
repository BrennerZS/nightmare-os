#!/usr/bin/env bash
# Thin wrapper: fail (exit 3/4/5, see docs/BUILD.md) when the ISO is over the project limit.
set -euo pipefail
exec python3 -I "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/nm.py" sizegate "$@"
