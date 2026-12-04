# Ebb Python reader

`velella_ebb` reads Ebb lifecycle registries, data bundles, and maintainer declarations. It uses the Python 3.11+ standard library at runtime. It reads data when you supply a file path or URL.

Install a wheel you built from this checkout.

```sh
python -m build
python -m pip install dist/*.whl
```

Evaluate a registry file from [velella-sh/ebb](https://github.com/velella-sh/ebb), for example `registry/npm.json`.

```python
from velella_ebb import load

reader = load("registry/npm.json")
result = reader.check("pkg:npm/next", "12.3.4")
print(result.status, result.event, result.deadline)
for rule in result.matched_rules:
    print(rule["id"], rule["sources"])
```

Coverage is `affected`, `no-match` for a known component outside all matching ranges, or `unknown` when no component evidence was found. An applicable rule with an unparseable version gives `invalid-version`. Catch `UnsupportedScheme` when checking components outside SemVer, npm and PEP 440 (`pypi` and `pep440`). For a historical result, pass `as_of="2026-03-01"`.

The reader uses canonical PURL type, namespace and name. The shared upstream PURL vectors cover generic, GitHub, Go, npm and PyPI identities. Use `Reader(rules, aliases=...)` for a reviewed mapping from the stored PURL to its canonical alias. Optional predictions go in `Reader(rules, predictions=...)`. The result exposes predictions with their bounds and confidence.

For signed Ebb data releases, follow the [Sigstore verification commands](https://velella.sh/ebb/spec/1.0/distribution/#verify-a-published-ebb-bundle). Run `cosign verify-blob` against the exact bundle with the expected release-workflow identity and OIDC issuer. Pass the verified transport SHA-256 to `load(path, expected_sha256=...)`. The reader verifies each file's canonical SHA-256 and length, the manifest's content digest, and the optional exact-byte checksum. Supply a local path or trusted HTTP(S) URL.

Use `read_declaration(project_directory)` to read `lifecycle.json` and the Python manifest, or pass `format_="npm"` for an npm project. `project_declaration(declaration, evidence)` converts reviewed milestones to rules and CLE events. It retains an existing CLE URL for the caller to verify.

## Conformance baseline

The shared conformance suite comes from `velella-sh/ebb` commit `96ee2af85063b430471775f819eba48d2bb99a48`, pinned in `conformance.lock`. Ebb v0.2.1 is not tagged yet, so CI builds the suite from that commit with `tools/conformance-asset.py`, verifies the archive with `sha256sum --check`, and runs it with the Ebb CLI built from the same commit. After the signed `ebb-conformance-<version>.tar.gz` release asset exists, the baseline moves to it (velella-sh/ebb#1200). Release notes record this SHA.

Run the unit tests and the suite after installing the wheel. You need `git`, `python3` and Node.js 22.

```sh
tools/fetch-conformance.sh
python -m unittest discover -s tests
node .ebb/dist/src/cli.js conformance consumer \
  --schemes semver,npm,pep440,pypi \
  --profiles historical-projection,ebb.prediction.v1,purl-aliases \
  -- python conformance_adapter.py
node .ebb/dist/src/cli.js conformance consumer \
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
version=0.1.0
wheel_dir=$(mktemp -d)
python -m pip install pypi-attestations==0.0.32
python -m pip download --only-binary=:all: --no-deps --dest "$wheel_dir" "velella-ebb==$version"
python -m pypi_attestations verify pypi --repository https://github.com/velella-sh/ebb-python "$wheel_dir/velella_ebb-$version-py3-none-any.whl"
```
