#!/usr/bin/env bash
# Fetch the Ebb conformance suite from the signed release asset.
# Downloads ebb-conformance-<version>.tar.gz from the velella-sh/ebb GitHub Release,
# verifies it with sha256sum --check and gh attestation verify, and extracts it into
# the repository root (./conformance and ./schemas). Run it with the published CLI: npx @velella/ebb@<version>.
# Usage: tools/fetch-conformance.sh [version]   (default 0.2.2)
set -euo pipefail
cd "$(dirname "$0")/.."
version="${1:-0.2.2}"
name="ebb-conformance-$version.tar.gz"
out="$(mktemp -d)"
gh release download "v$version" --repo velella-sh/ebb --dir "$out" \
  --pattern "$name" --pattern "$name.sha256" --pattern "$name.sigstore.json"
(cd "$out" && sha256sum --check "$name.sha256")
verify=(gh attestation verify "$out/$name" --bundle "$out/$name.sigstore.json"
  --repo velella-sh/ebb --signer-workflow velella-sh/ebb/.github/workflows/conformance-asset.yml)
tag="v$version"
if ! "${verify[@]}" --source-ref "refs/tags/$tag"; then
  ref="$(jq -rn --arg ref "refs/tags/$tag" '$ref | @uri')"
  commit="$(gh api "repos/velella-sh/ebb/commits/$ref" --jq .sha)"
  [[ "$commit" =~ ^[0-9a-f]{40}$ ]]
  "${verify[@]}" --source-ref refs/heads/main \
    --predicate-type https://velella.sh/ebb/attestations/conformance-recovery/v1 --format json |
    jq -e --arg tag "$tag" --arg commit "$commit" \
      'any(.[]; .verificationResult.statement.predicate | .tag == $tag and .commit == $commit)' >/dev/null
fi
rm -rf conformance schemas
tar -xzf "$out/$name"
test -f conformance/vectors/matching.json
