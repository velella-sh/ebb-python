# Ebb Python reader

`velella_ebb` reads Ebb lifecycle registries, v2 data bundles (v1 was retired in Ebb 0.2.7), and maintainer declarations. It uses the Python 3.11+ standard library at runtime. It reads data when you supply a file path or URL.

## Install

Install a pinned version into a virtual environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install velella-ebb==0.4.0
```

## Check a component

Download the newest signed data from its fixed address and verify it in an empty directory. This needs curl and [Cosign](https://docs.sigstore.dev/cosign/system_config/installation/).

```sh
base=https://github.com/velella-sh/ebb/releases/download/data-latest
for file in ebb-data-latest.json ebb-data-latest.json.sigstore.json ebb-data-latest.json.sha256; do
  curl -fsSLO "$base/$file"
done
sha256sum --check ebb-data-latest.json.sha256
cosign verify-blob --bundle ebb-data-latest.json.sigstore.json \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity-regexp '^https://github\.com/velella-sh/ebb/\.github/workflows/data-release\.yml@refs/(?:tags/data-v\d{4}\.\d{2}\.\d{2}(?:\.\d+)?|heads/main)$' \
  ebb-data-latest.json
```

Save this as `check.py`.

```python
from velella_ebb import load

with open("ebb-data-latest.json.sha256") as file:
    digest = file.read().split()[0]
reader = load("ebb-data-latest.json", expected_sha256=digest)
result = reader.check("pkg:npm/next", "12.3.4")
print(result.verdict, result.event, result.deadline)
for rule in result.matched_rules:
    print(rule["id"], rule["sources"][0]["url"])
```

Run it.

```sh
python check.py
```

It prints the same answer as `ebb check`.

```text
unsupported end-of-support 2023-10-26
npm.package.next.12.support-end https://nextjs.org/support-policy
```

`result.verdict` is the status word that the Ebb TypeScript package and the other readers use: `deprecated`, `unsupported`, `end-of-life`, `removed` or `scheduled` when a rule matches, `ok` for a known component outside every range, and `no-data` when Ebb has no rules for the component or the version is older than every finished release line. For GHC, R, Zig, Julia, Unity, Unreal Engine, WordPress and Magento Open Source the vendor's support statement is recorded too: a version that no rule matches and the statement does not list is `no-data`, with `result.reason` set to `support-not-stated`. `result.support_statement` carries the statement's `url` and `accessedAt`. `no-data` is not evidence of support. An applicable rule with an unparseable version gives `None`. The reader orders every VERS scheme that Ebb data uses. `apk`, `deb` and `rpm` ranges match only exact builds. Any other scheme raises `UnsupportedScheme`.

## Results and options

`result.status` is deprecated and will be removed in the release after next. It keeps its old words for now: `affected`, `no-match`, `unknown` and `invalid-version`. The [status mapping](https://velella.sh/ebb/spec/status-words/) lists every value.

For a historical result, pass `as_of="2026-03-01"`.

The reader uses canonical PURL type, namespace and name. The shared upstream PURL vectors cover generic, GitHub, Go, npm and PyPI identities. Use `Reader(rules, aliases=...)` for a reviewed mapping from the stored PURL to its canonical alias. Optional predictions go in `Reader(rules, predictions=...)`. The result exposes predictions with their bounds and confidence.

## Optional rule fields

Entries in `matched_rules` expose `releaseDate` and `lts` when a rule records them. A missing date is unknown and a missing `lts` means no vendor designation. Neither changes the result. `load` rejects `lts: false` and a release date that is invalid or later than the deadline.

They also expose `releaseLineDeadlines`, `endOfLifeMonth`, `estimated` and `calendarSequence` when supplied. The reader derives `package` (npm and pub) and `action` (GitHub Actions) from the decoded PURL. A line map takes precedence over the rule deadline. The reader checks major.minor before major and leaves the date unknown for unlisted lines. Rules with `usageScope` set to `source` cannot match a component check.

Core values take precedence over legacy extensions. For releases without the new vectors, tests use a copy of [the upstream extension cases](https://github.com/velella-sh/ebb/blob/2f9dbc18ba3cafd1c1dbbf5b31333ac5ea83b69f/conformance/vectors/extension-fields.json).

## Verified data and declarations

For signed Ebb data releases, follow the [Sigstore verification commands](https://velella.sh/ebb/spec/distribution/#verify-a-published-ebb-bundle). Run `cosign verify-blob` against the exact bundle with the expected release-workflow identity and OIDC issuer. Pass the verified transport SHA-256 to `load(path, expected_sha256=...)`. The reader verifies each file's canonical SHA-256 and length, the manifest's content digest, and the optional exact-byte checksum. Supply a local path or trusted HTTP(S) URL.

Use `read_declaration(project_directory)` to read `lifecycle.json` and the Python manifest, or pass `format_="npm"` for an npm project. `project_declaration(declaration, evidence)` converts reviewed milestones to rules and CLE events. It retains an existing CLE URL for the caller to verify.

## Conformance baseline

The shared conformance suite is the `ebb-conformance-0.3.0.tar.gz` asset of the `velella-sh/ebb` v0.3.0 release (velella-sh/ebb#1200). `tools/fetch-conformance.sh` downloads it, verifies it with `sha256sum --check` and `gh attestation verify --source-ref refs/tags/v0.3.0`, and extracts it into `conformance/`. CI runs it with the published `@velella/ebb@0.3.0` CLI. Release notes name this asset version.

Run the unit tests and the suite after installing the wheel. You need the authenticated GitHub CLI (`gh`), `python3` and Node.js 22.

```sh
tools/fetch-conformance.sh
python -m unittest discover -s tests
npx @velella/ebb@0.3.0 conformance consumer \
  --schemes semver,npm,pep440,pypi \
  --profiles historical-projection,ebb.prediction.v1,purl-aliases,replacements \
  -- python conformance_adapter.py
for vector in replacements dates vers-edges; do
  npx @velella/ebb@0.3.0 conformance consumer --schemes semver,npm,pep440,pypi \
    --profiles historical-projection,ebb.prediction.v1,purl-aliases,replacements \
    --vectors "conformance/vectors/$vector.json" -- python conformance_adapter.py
done
npx @velella/ebb@0.3.0 conformance consumer \
  --vectors conformance/vectors/declaration.json --profiles maintainer-declaration \
  -- python conformance_adapter.py
```

The upstream PURL and VERS fixtures and the two registry files under `tests/fixtures/` are vendored copies and must stay byte-for-byte identical to their sources.

## Publishing the reader

For the first release, a maintainer registers a [pending Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) in their PyPI account using the following settings.

| Field | Value |
| --- | --- |
| PyPI project name | `velella-ebb` |
| GitHub owner | `velella-sh` |
| Repository name | `ebb-python` |
| Workflow filename | `release.yml` |
| GitHub environment | `pypi` |

The [release workflow](https://github.com/velella-sh/ebb-python/actions/workflows/release.yml) publishes the tested wheel and source distribution with attestations when a `v<version>` tag matches both distribution filenames. Publishing to PyPI is tracked in velella-sh/ebb#978.

After publication, verify the released wheel locally from a virtual environment. Set `version` to the version shown in the release run.

```sh
version=0.4.0
wheel_dir=$(mktemp -d)
python -m pip install pypi-attestations==0.0.32
python -m pip download --only-binary=:all: --no-deps --dest "$wheel_dir" "velella-ebb==$version"
python -m pypi_attestations verify pypi --repository https://github.com/velella-sh/ebb-python "$wheel_dir/velella_ebb-$version-py3-none-any.whl"
```

## Large data and parity

`load` accepts up to 512 MiB per file or HTTP response. Set a positive byte
limit with `load(path, max_bytes=64 * 1024 * 1024)`. Reuse the returned reader
to build the PURL index only once.

Set `EBB_SCALE_DIR` to the extracted `conformance/profiles/scale` directory and
run `PYTHONPATH=src python -m unittest discover -s tests -p test_parity.py -v`.
A local development run on macOS arm64 with Python 3.15.3 loaded and indexed
100,000 rules (305,915,381 bytes across 28 registry files) in 9.69 s and
checked all 1,000 vectors in 56.4 ms. These timings describe one development run.

The weekly CI job verifies the latest data release, pins the published Ebb CLI
to it, and compares coverage, event, deadline and ordered rule IDs for one query
per rule. Go module versions use SemVer. The reader also handles numeric dotted
releases for intdot, Maven, NuGet, Composer, Gem and Cargo. Vendor qualifiers
are limited to Maven Alpha/Beta/Final, numeric NuGet and Composer prereleases, and
NuGet build metadata.
APK, DEB and RPM support exact build lists only. Ordered distro ranges raise an unsupported scheme error.

## Release line states

`open_line_index` reads the [line index](https://velella.sh/ebb/spec/line-index/) that an Ebb data release carries as `ebb-lines-<version>.idx`. Verify its Sigstore bundle first. `lookup` takes a versionless package URL in canonical form and returns the state of each release line. A state never changes a verdict, and a quiet line is not end of life.

```python
from pathlib import Path

from velella_ebb import open_line_index

index = open_line_index(Path("ebb-lines-latest.idx").read_bytes())
states = index.lookup("pkg:npm/webpack")
```
