#!/usr/bin/env bash
# Download the pinned, published Ebb conformance asset and extract it into ./conformance.
# The release tag, suite version and archive digest are pinned in conformance.lock.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=../conformance.lock
. ./conformance.lock
dir="${RUNNER_TEMP:-$(mktemp -d)}/ebb-conformance-download"
rm -rf "$dir" conformance schemas && mkdir -p "$dir"
archive="ebb-conformance-${EBB_CONFORMANCE_VERSION}.tar.gz"
gh release download "$EBB_RELEASE_TAG" --repo velella-sh/ebb --dir "$dir" \
  --pattern "$archive" --pattern "$archive.sha256"
(cd "$dir" && sha256sum --check "$archive.sha256")
test "$(sha256sum "$dir/$archive" | cut -d' ' -f1)" = "$EBB_CONFORMANCE_SHA256"
gh attestation verify "$dir/$archive" --repo velella-sh/ebb
tar -xzf "$dir/$archive"
test -f conformance/vectors/matching.json
