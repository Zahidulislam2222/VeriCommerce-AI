#!/usr/bin/env bash
# Stage the same backend build context the deployment operator builds, for scanning in CI.
set -euo pipefail
target="${1:?Usage: image_context.sh TARGET_DIRECTORY}"
root="$(cd "$(dirname "$0")/../.." && pwd)"
rm -rf "$target"
mkdir -p "$target"
for name in requirements.txt requirements.lock build-requirements.lock os-requirements.lock build_os.py; do
  cp "$root/backend/$name" "$target/$name"
done
for name in vericommerce_core data migrations; do
  cp -R "$root/backend/$name" "$target/$name"
done
find "$target" \( -name __pycache__ -o -name '*.pyc' \) -prune -exec rm -rf {} +
cp "$root/infra/core/Dockerfile" "$root/infra/core/.dockerignore" "$target/"
