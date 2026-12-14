#!/usr/bin/env bash
# Shared environment for every packaging script in this repository.
# Sourced as `. "$(dirname "${BASH_SOURCE[0]}")/env.sh"` by the linux and
# freebsd package scripts.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST="${DIST:-$ROOT/dist/release}"
CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$ROOT/build}"

# The version lives in pyproject.toml. Read it without a Python dependency on
# the build host beyond python3 itself, which every packaging job has.
if [[ -z "${VERSION:-}" ]]; then
  VERSION="$(python3 - "$ROOT/pyproject.toml" <<'PY'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
match = re.search(r'^\[project\].*?^version\s*=\s*"([^"]+)"', text, re.S | re.M)
if not match:
    raise SystemExit("could not read version from pyproject.toml")
print(match.group(1))
PY
)"
fi
export ROOT DIST CARGO_TARGET_DIR VERSION

# Defaults used when a build job does not supply them.
: "${VECTORCRAFT_BUILD_DATE:=$(date -u +%F)}"
export VECTORCRAFT_BUILD_DATE

warn() { echo "warning: $*" >&2; }
copy_docs() {
  local destination="$1"
  mkdir -p "$destination"
  for name in README.md LICENSE COPYING; do
    if [[ -f "$ROOT/$name" ]]; then cp "$ROOT/$name" "$destination/"; fi
  done
}
