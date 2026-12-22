# Reference

[Configuration](#configuration) · [CLI](#cli) · [What gets compared](#what-gets-compared)

## Configuration

Settings live in `[tool.contract-warden]` in the nearest `pyproject.toml`, searching up from the current
directory. A non-empty environment variable overrides the file. Unknown keys or invalid values stop
the command with an error.

| Key | Env var | Default | Meaning |
|---|---|---|---|
| `repository` | `CONTRACT_WARDEN_REPOSITORY` | — | Unique name of this repository; owns its published contracts. Required. |
| `s3_bucket` | `CONTRACT_WARDEN_S3_BUCKET` | — | Bucket shared by all repositories. Required. |
| `s3_prefix` | `CONTRACT_WARDEN_S3_PREFIX` | `contract_tests` | Key prefix inside the bucket. |
| `store` | `CONTRACT_WARDEN_STORE` | `s3` | Store backend (only `s3` today). |
| `exclude` | — | virtualenvs, caches, `.git`, top-level `build/` and `dist/`, … | Extra regexes for directories (ending in `/`) or files, relative to the project root, not to scan. |

Contracts are stored as `<s3_prefix>/<topic>/<role>/<repository>/<Class>.json`.

### Scanning

The project root is the directory of the `pyproject.toml` with `[tool.contract-warden]`, or the current
directory when there is none. Every `.py` file under it is imported, so install your project's
dependencies wherever `contract-warden` runs. A file that fails to import stops the command, so a partial
scan never passes or prunes. The root is put on `sys.path`, and a file in a package is imported by
its package name, so imports work as they do when your project runs.

### AWS credentials

Resolved by boto3's standard chain: `AWS_*` env vars, an IAM role (e.g. GitHub OIDC), a profile or
SSO. `AWS_DEFAULT_REGION` and `AWS_ENDPOINT_URL` work as usual. Never put credentials in
`pyproject.toml`.

| Commands | S3 permissions |
|---|---|
| `validate-contracts` | `s3:ListBucket` on the bucket, `s3:GetObject` on `<bucket>/<s3_prefix>/*` |
| `publish-contracts` | the above, plus `s3:PutObject` and `s3:DeleteObject` |

## CLI

| Command | What it does |
|---|---|
| `contract-warden publish-contracts` | Writes your local contracts to the store, skipping unchanged ones, and prunes contracts whose class was renamed or removed. Writes nothing if any class fails to parse or two classes share a topic, role and class name. Fails if no `@contract` class is found, instead of pruning everything. |
| `contract-warden validate-contracts` | Compares your local schemas with their published counterparts. Use on PRs. Fails if no `@contract` class is found. |

| Flag | Commands | Effect |
|---|---|---|
| `--verbose` | all | Also list unchanged / passing contracts without warnings |
| `--markdown` | `validate-contracts` | Format the report for a PR comment |
| `--dry-run` | `validate-contracts` | Report, but always exit 0 |
| `--allow-empty` | `publish-contracts`, `validate-contracts` | Accept a scan with no `@contract` classes; publishing then removes all of this repository's contracts |

Exit code `1` means a breaking change, a failed publish, or an error; otherwise `0`. Warnings don't fail,
but they are always listed. `contract-warden --version` prints the installed version.

A PR is compared with what the other repositories have published, not with their open PRs. Two PRs that
break only each other both pass; once both are merged, the next PR in either repository fails.

### Safe plans

`validate-contracts` adds a safe plan to every breaking change. Deploy each step before you start
the next one.

| What breaks | Safe plan |
|---|---|
| A type or format changes, or the producer renames or removes a field | Send the new field next to the old one, and remove the old one when no consumer reads it |
| Datetimes change between naive and timezone-aware | Consumer accepts both first (a plain `DateTime()`), then the producer changes, then the consumer can accept only the new kind |
| The producer sends more than before: null, a missing field, a new value, an undeclared field or a looser object shape | Consumer first, then the producer |
| The consumer accepts less than before, or needs a new field | Producer first, then the consumer |

"Producer first" means changing what is really sent: marking a field `required` is not enough, because
`dump()` doesn't check it.

## What gets compared

Contracts describe what crosses the wire: producers leave out `load_only` fields, consumers
`dump_only` fields.

**Compared**, recursively through nested schemas, list items and dict values:

- Wire name (`data_key` if set)
- JSON type: `string`, `integer`, `number`, `boolean`, `array`, `object`. Types follow the wire
  format: `UUID`, `Email` and dates are `string`; `DateTime(format="timestamp")` is `number`. A
  producer `integer` satisfies a consumer `number`. A number sent with `as_string=True` can be read
  as a `string` or as a number.
- Object shape — open map (`Dict()`), typed map (`Dict(values=…)`) or fixed object (`Nested`): the
  producer may not be looser than the consumer
- Required and nullable. A producer field with a `dump_default` counts as required: `dump()` always
  sends it.
- Allowed values from `OneOf` or `Enum` (names by default, values with `by_value=True`)
- Unknown-field policy (`RAISE` / `EXCLUDE` / `INCLUDE`), including a `Nested(unknown=…)` override
- `DateTime` / `Date` / `Time` formats (the field's, else `Meta`'s, else ISO): producer-formatted
  samples must parse on the consumer, so `%Y-%m-%dT%H:%M:%S+00:00` passes an ISO consumer but a
  bare date fails a `DateTime` one. Timestamp units must match.
- Timezone awareness: `NaiveDateTime()` accepts only naive, `AwareDateTime()` only aware, unless
  given a timezone. A plain producer `DateTime` may send both, so it fails against either. Use
  `AwareDateTime` or `NaiveDateTime` on the producer to say which one it sends. The same goes for a
  consumer format with `%z`: Python reads a value without an offset there only since 3.15.

**Not compared:** other validators (`Length`, `Range`, `Regexp`, …), `Email` / `URL` formats,
`Integer(strict=True)`, defaults, and schema hooks.

**Type `any`, with a warning:** `Tuple`, `Method`, `Function`, `Raw`, `Constant`, `TimeDelta`,
`Pluck`, custom fields, and `Enum(by_value=True)` with mixed value types. Their presence, `required`
and `allow_none` are compared; their type is not.

**Inheritance:** inherited fields and `Meta` count, so a base schema needs no decorator. A subclass is
a contract only if it is decorated itself.

**Producers are trusted:** schemas are compared, not the messages sent. Marshmallow's `dump()` doesn't
enforce `required`, `allow_none` or `OneOf`.

**Marshmallow versions:** 3.18 and later, including 4.

**Message types:** when one topic carries several, name each with
`@contract(topic="orders", message_type="OrderCreated", role=Role.PRODUCER)`. Only schemas of the same
type are compared, so spell it the same on both sides. A schema without a `message_type` is compared
with every type on the topic, which fits a consumer that reads them all with one schema. A type
nobody reads, or nobody sends, gets a `COUNTERPART_MISMATCH` warning.

**Topics and keys:** a topic may contain `/` but no empty segment; `repository` may not contain `/`.
Objects in the bucket that are not contract keys are ignored; a contract key holding an unreadable
contract stops the command with an error naming it.

**Upgrading:** contracts carry a `format_version`, and each release reads only its own. A contract in
any other format is skipped with an `UNSUPPORTED_FORMAT` warning, so it does not block the other
contracts; republish it with `contract-warden publish-contracts`.
