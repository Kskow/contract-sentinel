[![PyPI version](https://img.shields.io/github/v/tag/Kskow/contract-warden?label=pypi)](https://pypi.org/project/contract-warden/)
[![Python versions](https://img.shields.io/pypi/pyversions/contract-warden?label=python)](https://pypi.org/project/contract-warden/)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Kskow/contract-warden/blob/main/LICENSE)
[![CI](https://github.com/Kskow/contract-warden/actions/workflows/quality.yml/badge.svg)](https://github.com/Kskow/contract-warden/actions/workflows/quality.yml)

# Contract Warden

Contract testing for Python services **without a broker**. Contract Warden reads your schema classes, stores their contracts in your own S3 bucket, and fails CI when a change would break another service.

- **You own the contracts** — they live in your bucket, not a vendor's broker.
- **Breaking changes fail the PR**, not production.
- **Deterministic, open rules** — every check is plain code you can read.

## How it works

1. Mark schemas with `@contract`.
2. Run two commands in each repository's CI ([example workflow](https://github.com/Kskow/contract-warden/blob/main/docs/getting-started.md#5-add-ci-to-both-repositories)):
   - **On a PR**, `validate-contracts` compares its schemas with the other side's published contracts and exits `1` on a breaking change.
   - **On merge to main**, `publish-contracts` stores its contracts in S3.

![Each service validates its pull requests against the other's contract in a shared S3 bucket. A breaking change fails the PR; a compatible one passes, and merging to main publishes the service's own contract](https://raw.githubusercontent.com/Kskow/contract-warden/main/docs/how-it-works.svg)

| | Supported | Planned |
|---|---|---|
| Schemas | Marshmallow 3.18+ & 4 | Pydantic |
| Stores | AWS S3 | GCS, Azure Blob |
| Validation | Deterministic diff | AI semantic audit |

## Installation

```bash
pip install "contract-warden[all]"   # or pick extras: [marshmallow], [s3]
```

## Quickstart

```toml
# pyproject.toml
[tool.contract-warden]
repository = "orders-service"
s3_bucket  = "my-contracts"
```

```python
from marshmallow import Schema, fields
from contract_warden import contract, Role


@contract(topic="orders", message_type="OrderCreated", role=Role.PRODUCER)
class OrderCreated(Schema):
    id = fields.Integer(required=True)
    amount = fields.Float(required=True)
```

`message_type` is optional: it tells apart the messages of a topic that carries several
([how it works](https://github.com/Kskow/contract-warden/blob/main/docs/reference.md#what-gets-compared)).

```bash
# with AWS credentials in the environment
contract-warden publish-contracts   # on merge to main
contract-warden validate-contracts  # on pull requests
```

## Documentation

- [Getting started](https://github.com/Kskow/contract-warden/blob/main/docs/getting-started.md) — two repositories, permissions and CI
- [Reference](https://github.com/Kskow/contract-warden/blob/main/docs/reference.md) — configuration, CLI, what gets compared
- [Contributing](https://github.com/Kskow/contract-warden/blob/main/contributors/contributing.md) — local setup and how to add rules, parsers or stores
