#!/usr/bin/env bash
# Independence guard: this repository must not reuse another project's files or build scripts.
# Fails on references to the previously named base project outside the documents that discuss it.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo"
pattern='dreaming[ _-]?os'
allowed=(docs/INDEPENDENCE.md scripts/check-independence.sh tests/ AUDIT-REPORT.md docs/ENVIRONMENT-AUDIT.md docs/AUDIT-REPORT.md)
hits=$(grep -rniE "$pattern" --exclude-dir=.git --exclude-dir=build --exclude-dir=__pycache__ . || true)
for a in "${allowed[@]}"; do
    hits=$(grep -v -F "./$a" <<<"$hits" || true)
done
if [[ -n $hits ]]; then
    echo "independence check FAILED: unexpected references:" >&2
    echo "$hits" >&2
    exit 1
fi
echo "independence check ok: no references outside the documents that discuss it"
