[![PyPI version](https://img.shields.io/pypi/v/contract-sentinel)](https://pypi.org/project/contract-sentinel/)
[![Python versions](https://img.shields.io/pypi/pyversions/contract-sentinel)](https://pypi.org/project/contract-sentinel/)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/Kskow/contract-sentinel/actions/workflows/quality.yml/badge.svg)](https://github.com/Kskow/contract-sentinel/actions/workflows/quality.yml)

# Contract Sentinel

Contract Sentinel is an open-source Python contract testing tool that **eliminates the need for a central broker**. It introspects your schema classes at runtime, stores contracts in your own S3 bucket, and runs a Hard Diff validation to distinguish safe schema changes from breaking ones — failing CI before a breaking change ever reaches production.

## Why Contract Sentinel?

| Problem | Solution |
|---|---|
| Pact/Broker = vendor lock-in | You own your contracts — stored in your S3 bucket |
| Schema drift goes undetected until prod | CI gate fails on breaking changes before merge |
| Opaque validation rules | All validation logic is open source and auditable |

## How It Works

1. **Discover** — Sentinel scans for classes decorated with `@contract`
2. **Publish** — Parsed schemas are serialised and stored in your S3 bucket on merge to main
3. **Compare** — Hard Diff compares the local schema against the published registry version on PR
4. **Gate** — Exit `0` (safe) or `1` (breaking) drives your CI pass/fail

## What's Supported

| Concern | Supported | Planned |
|---|---|---|
| Schema frameworks | Marshmallow 3 & 4 | Pydantic, attrs, dataclasses |
| Contract stores | AWS S3 | GCS, Azure Blob |
| Validation | Hard Diff (deterministic) | AI Semantic Audit |

## Installation

```bash
pip install contract-sentinel              # core only (no schema parser, no store)
pip install contract-sentinel[marshmallow] # + marshmallow parser
pip install contract-sentinel[s3]          # + S3 store
pip install contract-sentinel[all]         # everything
```

## Quickstart

The steps below set up one repository. For a producer and a consumer in two repositories, with IAM permissions and a complete CI workflow, see [Getting started](docs/getting-started.md).

### 1. Configure your project

Add a `[tool.sentinel]` table to your `pyproject.toml`. Non-secret config lives here — it's version-controlled alongside your code and automatically picked up by every `sentinel` command (the nearest `pyproject.toml` with a `[tool.sentinel]` table, searching up from the current directory), so you never repeat it in CI:

```toml
[tool.sentinel]
repository = "my-service"    # owner of these contracts in the registry (part of every key)
s3_bucket  = "my-contracts"  # S3 bucket where contracts are stored
s3_prefix  = "contract_tests" # key prefix inside the bucket
```

Alternatively, each can be set as an environment variable with the `SENTINEL_` prefix: `SENTINEL_REPOSITORY`, `SENTINEL_S3_BUCKET`, `SENTINEL_S3_PREFIX`. A non-empty environment variable takes precedence over `pyproject.toml`, so a CI job can override a committed value. An unknown key or an invalid value in `[tool.sentinel]` stops the command with an error, so a typo never falls back to a default silently.

AWS credentials never go in `pyproject.toml`. They are resolved by boto3's standard chain: `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` CI secrets as in the examples below, an assumed IAM role (e.g. GitHub OIDC via `aws-actions/configure-aws-credentials`), a profile or SSO. `AWS_DEFAULT_REGION` and `AWS_ENDPOINT_URL` are honoured the same way.

Every `.py` file under `--path` is imported to find `@contract` classes. A file that cannot be imported stops the command, so a partial scan never passes validation or prunes published contracts. Skip directories that should not be scanned with `exclude`, a list of regexes matched against directory paths relative to `--path` (virtualenvs, `__pycache__`, `node_modules`, `.git` and similar are skipped by default):

```toml
[tool.sentinel]
exclude = ["(^|/)scripts/"]
```

### 2. Mark your schemas

Decorate your Marshmallow schemas with `@contract`, declaring the topic name and whether this service is the producer or consumer of that schema:

```python
from marshmallow import Schema, fields
from contract_sentinel import contract, Role

@contract(topic="orders", role=Role.PRODUCER)
class OrderSchema(Schema):
    id = fields.Integer(required=True)
    status = fields.String(required=True)
    amount = fields.Float(required=True)
```

Inherited fields and `Meta` options are part of the contract, so a shared base schema needs no decorator of its own. A subclass of a `@contract` class is not a contract unless it is decorated too, with its own topic and role.

### 3. Publish and validate on merge to main

Add a job that runs after your tests pass on `main`. It publishes your updated schemas and then immediately validates all contracts in the registry — catching cross-service breakage the moment it lands. The job also needs your project's own dependencies installed, because the scan imports your schema modules:

```yaml
publish-contracts:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4
    - run: pip install contract-sentinel[all]
    - run: sentinel publish-contracts
      env:
        AWS_DEFAULT_REGION: us-east-1
        AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}
        AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
    - run: sentinel validate-published-contracts
      env:
        AWS_DEFAULT_REGION: us-east-1
        AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}
        AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
```

### 4. Validate on PR

Add a job that runs on every pull request. It compares local schemas against the published contracts and fails if a breaking change is detected:

```yaml
validate-contracts:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4
    - run: pip install contract-sentinel[all]
    - run: sentinel validate-local-contracts
      env:
        AWS_DEFAULT_REGION: us-east-1
        AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}
        AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
```

## CLI Reference

| Command | Flag | Default | Description |
|---|---|---|---|
| `sentinel publish-contracts` | `--path` | `.` | Directory to scan for `@contract` classes |
| | `--verbose` | off | Show unchanged schemas |
| `sentinel validate-local-contracts` | `--path` | `.` | Directory to scan for `@contract` classes |
| | `--dry-run` | off | Print report but always exit 0 |
| | `--verbose` | off | Show passing contracts |
| | `--how-to-fix` | off | Print copy-paste fix suggestions for each failing pair |
| | `--markdown` | off | Format output as Markdown for use as a PR comment |
| `sentinel validate-published-contracts` | `--dry-run` | off | Print report but always exit 0 |
| | `--verbose` | off | Show passing contracts |
| | `--how-to-fix` | off | Print copy-paste fix suggestions for each failing pair |
| | `--markdown` | off | Format output as Markdown for use as a PR comment |

## What Gets Compared

Contracts describe what goes over the wire. A producer contract leaves out `load_only` fields (never sent); a consumer contract leaves out `dump_only` fields (rejected as unknown on load).

**Compared for every field:**
- Wire name (`data_key` if set)
- JSON type: `string`, `integer`, `number`, `boolean`, `array`, `object` — recursively for array items, map values and nested schemas (map keys are always strings in JSON, so they are not compared)
- Object shape: an open map (`Dict()`), a typed map (`Dict(values=…)`) or a fixed-schema object (`Nested`) — a producer may not be less constrained than its consumer
- Required and nullable
- Allowed values from `validate.OneOf` or `fields.Enum` (member names by default, member values with `by_value=True`)
- The schema's unknown-field policy (`RAISE` / `EXCLUDE` / `INCLUDE`)

The type follows the wire format: `UUID`, `Email`, `URL`, `IP*` and temporal fields are plain `string`; numbers with `as_string=True` are `string`; `DateTime(format="timestamp")` is `number`. A producer `integer` is accepted where the consumer expects a `number` (every integer is a valid number); the reverse is a mismatch.

**Not compared:** other validators (`Length`, `Range`, `Regexp`, …), string formats (UUID, email, naive vs aware datetimes), `load_default` / `dump_default`, and schema hooks (`@validates_schema`, `@pre_load`, …).

**Skipped with a warning** (no contract entry, so mismatches in them are not caught): `Tuple`, `Method`, `Function`, `Raw`, `Constant`, `TimeDelta`, `Pluck`, custom field classes, and `Enum(by_value=True)` with mixed value types.

**Producer contracts are declarations.** Contract Sentinel compares schemas, not the messages your code sends. Marshmallow's `dump()` does not enforce `required`, `allow_none` or `OneOf`, so a producer schema that declares them is trusted as written.

**Upgrading:** stored contracts carry a `format_version`. Validation stops with an error naming any contract written in a different format — republish it with `sentinel publish-contracts` (publishing overwrites the old file).

---

## Contributing

See `contributors/contributing.md` for local setup instructions, the full `just` command reference, and the PR workflow. To extend the library — adding a new validation rule, schema parser, or contract store — see the how-to guides in the same directory.
