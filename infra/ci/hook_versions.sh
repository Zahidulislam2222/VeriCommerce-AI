#!/usr/bin/env bash
# Fail when local commit-hook scanners drift from the versions CI pins. Pins come from their
# single owners: .github/security-requirements.txt (semgrep), infra/ci/checks.py
# bandit-requirement (bandit) and GITLEAKS_VERSION in .github/workflows/security.yml.
# Usage: hook_versions.sh [PYTHON_WITH_BANDIT]
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
python="${1:-python3}"
pin() { sed -n "s/^$1==\([0-9.]*\)$/\1/p" "$root/.github/security-requirements.txt"; }
want_gitleaks="$(sed -n 's/^ *GITLEAKS_VERSION: *\([0-9.]*\)$/\1/p' "$root/.github/workflows/security.yml")"
version() { grep -o -E '[0-9]+\.[0-9]+\.[0-9]+' | head -1; }
have_gitleaks="$(gitleaks version 2>&1 | version || true)"
have_semgrep="$(semgrep --version --disable-version-check 2>&1 | version || true)"
have_bandit="$("$python" -m bandit --version 2>&1 | version || true)"
status=0
check() {
  if [ -z "$3" ] || [ "$2" != "$3" ]; then echo "$1: installed ${2:-missing}, pinned ${3:-unknown}" >&2; status=1; fi
}
check gitleaks "$have_gitleaks" "$want_gitleaks"
check semgrep "$have_semgrep" "$(pin semgrep)"
check bandit "$have_bandit" "$(python3 "$root/infra/ci/checks.py" bandit-requirement | sed -n 's/^bandit==\([0-9.]*\)$/\1/p')"
exit "$status"
