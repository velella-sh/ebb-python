#!/usr/bin/env bash
# Build the conformance suite from the pinned commit of velella-sh/ebb.
# Checks out that SHA into ./.ebb, builds ebb-conformance-<version>.tar.gz with
# tools/conformance-asset.py, verifies it with sha256sum, extracts it into
# ./conformance, and builds the Ebb CLI that runs it (.ebb/dist/src/cli.js).
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=../conformance.lock
. ./conformance.lock
rm -rf .ebb conformance schemas
git init -q .ebb
git -C .ebb fetch -q --depth 1 https://github.com/velella-sh/ebb.git "$EBB_CONFORMANCE_SHA"
git -C .ebb checkout -q FETCH_HEAD
test "$(git -C .ebb rev-parse HEAD)" = "$EBB_CONFORMANCE_SHA"
out="$(mktemp -d)"
python3 .ebb/tools/conformance-asset.py "$out"
(cd "$out" && sha256sum --check ./*.sha256)
tar -xzf "$out"/*.tar.gz
test -f conformance/vectors/matching.json
(cd .ebb && npm ci --no-audit --no-fund && npm run build)
