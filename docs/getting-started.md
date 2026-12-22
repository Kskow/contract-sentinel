# Getting started: two repositories

A producer (`orders-service`) and a consumer (`billing-service`) exchange messages on
the `orders` topic. Both share one S3 bucket; there is no server to run.

## 1. Create the shared bucket

Create a bucket both repositories' CI can reach, e.g. `acme-contracts`. Pull-request jobs need read
access, main-branch jobs write access — see [S3 permissions](reference.md#aws-credentials).

## 2. Configure both repositories

```bash
pip install "contract-warden[all]"
```

```toml
# pyproject.toml
[tool.contract-warden]
repository = "orders-service"   # "billing-service" in the other repository
s3_bucket  = "acme-contracts"
```

`repository` must be unique; `s3_bucket` and `s3_prefix` must match, or the repositories won't see
each other.

## 3. Mark the schemas

Use the same topic and message type on both sides:

```python
# orders-service
from marshmallow import Schema, fields
from contract_warden import contract, Role


@contract(topic="orders", message_type="OrderCreated", role=Role.PRODUCER)
class OrderCreated(Schema):
    id = fields.Integer(required=True)
    amount = fields.Float(required=True)
```

```python
# billing-service
from marshmallow import EXCLUDE, Schema, fields
from contract_warden import contract, Role


@contract(topic="orders", message_type="OrderCreated", role=Role.CONSUMER)
class OrderCreatedEvent(Schema):
    class Meta:
        unknown = EXCLUDE  # ignore producer fields billing doesn't read

    id = fields.Integer(required=True)
    amount = fields.Float(required=True)
```

`message_type` is optional: it tells apart the messages of a topic that carries several. See
[Message types](reference.md#what-gets-compared).

## 4. Publish once

```bash
contract-warden publish-contracts   # in each repository, from main
contract-warden validate-contracts  # from either: PASSED
```

Until both sides are published, validation passes with a `COUNTERPART_MISMATCH` warning.

## 5. Add CI to both repositories

```yaml
# .github/workflows/contracts.yml
on:
  pull_request:
  push:
    branches: [main]

permissions:
  id-token: write   # GitHub OIDC; static AWS_* secrets work too
  contents: read

jobs:
  contracts:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      # Your project's dependencies too: the scan imports your schema modules.
      - run: pip install "contract-warden[all]"
      - uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ github.event_name == 'push' && vars.CONTRACTS_WRITE_ROLE || vars.CONTRACTS_READ_ROLE }}
          aws-region: eu-west-1

      - if: github.event_name == 'pull_request'
        run: contract-warden validate-contracts --markdown >> "$GITHUB_STEP_SUMMARY"

      - if: github.event_name == 'push'
        run: contract-warden publish-contracts
```

## 6. A breaking change

An `orders-service` PR that renames `amount` to `total` fails. The report is on the workflow run's
**Summary** page. In a terminal, without `--markdown`, it looks like this:

```
Contract Validation — FAILED
1 breaking change, 0 warnings

✗  orders

   orders-service/OrderCreated → billing-service/OrderCreatedEvent

     ✗  Field 'amount' is missing in Producer but required in Consumer.  [MISSING_FIELD]
        Safe plan: send the new field next to the old one, and remove the old one when no consumer reads it.
```

The [safe plan](reference.md#safe-plans) tells who has to deploy first. See the [CLI](reference.md#cli)
for flags.

## Try it on LocalStack

```bash
docker run -d -p 4566:4566 localstack/localstack:4.14
export AWS_ENDPOINT_URL=http://localhost:4566 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1
aws s3 mb s3://acme-contracts
```

Then run step 4 by hand, rename the field as in step 6, and check it with
`contract-warden validate-contracts`.
