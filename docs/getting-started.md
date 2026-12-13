# Setting up Contract Sentinel across two repositories

This walk-through connects a producer (`orders-service`) and a consumer (`billing-service`) that exchange
an `orders.created` message. Both repositories share one S3 bucket. Contract Sentinel needs no server.

## 1. Create the shared bucket

Create one S3 bucket that both repositories' CI can reach, for example `acme-contracts`. Contracts are
stored as `<s3_prefix>/<topic>/<role>/<repository>/<Class>.json`.

Grant each CI role this access (least privilege):

| Job | Actions |
|---|---|
| Pull request (validate) | `s3:ListBucket` on the bucket, `s3:GetObject` on `acme-contracts/contract_tests/*` |
| Main (publish + validate) | the above plus `s3:PutObject` and `s3:DeleteObject` (pruning renamed classes) |

## 2. Install and configure each repository

```bash
pip install "contract-sentinel[all]"   # or: uv add --dev "contract-sentinel[all]"
```

`orders-service/pyproject.toml`:

```toml
[tool.sentinel]
repository = "orders-service"
s3_bucket  = "acme-contracts"
```

`billing-service/pyproject.toml`:

```toml
[tool.sentinel]
repository = "billing-service"
s3_bucket  = "acme-contracts"
```

`repository` must be unique per repository: it owns the published keys and scopes pruning. Keep
`s3_bucket` and `s3_prefix` (default `contract_tests`) identical in both repositories, or they will not
see each other. Any setting can be overridden in CI with `SENTINEL_REPOSITORY`, `SENTINEL_S3_BUCKET` or
`SENTINEL_S3_PREFIX`.

## 3. Mark the schemas

Use the same topic on both sides.

```python
# orders-service
from marshmallow import Schema, fields
from contract_sentinel import contract, Role

@contract(topic="orders.created", role=Role.PRODUCER)
class OrderCreated(Schema):
    id = fields.Integer(required=True)
    status = fields.String(required=True)
    amount = fields.Float(required=True)
```

```python
# billing-service
from marshmallow import Schema, fields, EXCLUDE
from contract_sentinel import contract, Role

@contract(topic="orders.created", role=Role.CONSUMER)
class OrderCreatedEvent(Schema):
    class Meta:
        unknown = EXCLUDE        # ignore producer fields billing does not read
    id = fields.Integer(required=True)
    amount = fields.Float(required=True)
```

Every `.py` file under `--path` (default `.`) is imported. Skip scripts or generated code with
`exclude = ["(^|/)scripts/"]` in `[tool.sentinel]`.

## 4. Bootstrap the registry

From each repository's main branch, once:

```bash
sentinel publish-contracts            # in orders-service
sentinel publish-contracts            # in billing-service
sentinel validate-published-contracts # from either; should print PASSED
```

Until the other side is published, validation passes with a `COUNTERPART_MISMATCH` warning (a topic with a producer but no consumer, or the reverse).

## 5. Add the CI jobs to both repositories

Credentials come from boto3's standard chain. The example uses GitHub OIDC; static
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` secrets work too.

```yaml
# .github/workflows/contracts.yml
on:
  pull_request:
  push:
    branches: [main]

permissions:
  id-token: write
  contents: read

jobs:
  contracts:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install "contract-sentinel[all]"   # plus your project's dependencies
      - uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ github.event_name == 'push' && vars.CONTRACTS_WRITE_ROLE || vars.CONTRACTS_READ_ROLE }}
          aws-region: eu-west-1

      # Pull request: are my local schemas still compatible with what the other side published?
      - if: github.event_name == 'pull_request'
        run: sentinel validate-local-contracts --how-to-fix

      # Merge to main: publish my schemas, then re-check the whole registry.
      - if: github.event_name == 'push'
        run: |
          sentinel publish-contracts
          sentinel validate-published-contracts
```

Install the project's own dependencies too: the scan imports your schema modules, and a file that
cannot be imported fails the run instead of being skipped.

## 6. What a breaking change looks like

If an `orders-service` PR renames `amount` to `total`, its `validate-local-contracts` job fails:

```
Contract Validation — FAILED

  ✗  orders.created
       orders-service/OrderCreated vs billing-service/OrderCreatedEvent
         [CRITICAL] MISSING_FIELD @ amount
         Field 'amount' is missing in Producer but required in Consumer.
```

`--how-to-fix` adds fix suggestions labelled for your side and theirs. `--markdown` formats the report for
a PR comment, and `--dry-run` reports without failing the job.

## Try it locally first

Point both repositories at LocalStack instead of AWS:

```bash
docker run -d -p 4566:4566 localstack/localstack:3
export AWS_ENDPOINT_URL=http://localhost:4566 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1
aws --endpoint-url $AWS_ENDPOINT_URL s3 mb s3://acme-contracts
```

Then run steps 4 and 6 by hand in each repository.
