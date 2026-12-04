#!/usr/bin/env bash
# Fetch the Ebb conformance suite from the signed release asset.
# Downloads ebb-conformance-<version>.tar.gz from the velella-sh/ebb GitHub Release,
# verifies it with sha256sum --check and gh attestation verify, and extracts it into
# ./conformance-asset. Run it with the published CLI: npx @velella/ebb@<version>.
# Usage: tools/fetch-conformance-asset.sh [version]   (default 0.2.1)
set -euo pipefail
cd "$(dirname "$0")/.."
version="${1:-0.2.1}"
name="ebb-conformance-$version.tar.gz"
out="$(mktemp -d)"
gh release download "v$version" --repo velella-sh/ebb --dir "$out" \
  --pattern "$name" --pattern "$name.sha256" --pattern "$name.sigstore.json"
(cd "$out" && sha256sum --check "$name.sha256")
gh attestation verify "$out/$name" --repo velella-sh/ebb --source-ref "refs/tags/v$version"
rm -rf conformance-asset && mkdir conformance-asset
tar -xzf "$out/$name" -C conformance-asset
test -f conformance-asset/conformance/vectors/matching.json
