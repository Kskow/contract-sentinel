# Changelog: simplification

Lines added / removed per iteration, without `uv.lock` and this file. Iterations 1–4 kept the
original 308 tests green without touching them.

| # | Iteration | Code | Tests | Tooling + docs |
|---|---|---|---|---|
| 1 | Marshmallow 3.18+ | +110 −148 | – | +5 −7 |
| 2 | Domain | +240 −480 | – | +1 −1 |
| 3 | Adapters, services, CLI | +463 −618 | – | – |
| 4 | Pipelines | +1 −7 | – | +56 −165 |
| 5 | Tests, and code only they used | +56 −129 | +1087 −2903 | – |
| 6 | Final review | +5 −11 | +13 −13 | +20 −32 |
| 7 | `patch` and extra validation | +2 −2 | +187 −60 | +1 −0 |
| | **Total against `main`** | **+831 −1349** | **+1217 −2906** | **+82 −204** |

## 1. Marshmallow 3.18+

- Dropped Marshmallow 3.13–3.17 and the `setuptools` workaround; `fields.Enum` always exists now.
- Parser: one `_parse_type` dispatch, no `None` results, no `dataclasses.replace`.

## 2. Domain

- Removed `TYPE_CHECKING` blocks and most `from __future__` imports, and ruff's `TCH` rule that
  required them.
- `to_dict()` uses `dataclasses.asdict`; `StrEnum` members are used directly, without `.value`.
- Engine: plain loops instead of `map` and `itertools`. Format rule: one place builds the violation.

## 3. Adapters, services, CLI

- One `SentinelGroup` prints errors for every command, instead of a decorator on each.
- Reports are printed line by line; config is read by one `_read_setting()` helper.
- No `lambda`, `functools`, walrus operators or multi-line comprehensions; docstrings cut to what
  the code does not say.

## 4. Pipelines

- CI runs `just check`, the same containers as locally, on Python 3.12, 3.13, 3.14 and 3.15.
- `PYTHON_VERSION=3.15 just check` does the same locally. No `.env` copy or `just docker-up` needed.
- The virtualenv lives in the image, not in the mounted folder: the gate takes about 30 s, was 69 s.
- Removed `.python-version`, the `just ci`, `test-seq`, `test-cov`, `format`, `docker-up`, `logs` and
  `docker-prune` recipes, and settings that repeated defaults.

## 5. Tests, and code only they used

- 308 tests became 214: no mocks, one scenario per behaviour, real schemas instead of fake parsers.
- Removed `Violation.producer` / `.consumer` (never read), the `list_files` prefix (always empty),
  the class loader's re-scan support, the parser cache and the `exclude` de-duplication.

## 6. Final review

- Removed one redundant check and added one missing test, found by injecting 45 hand-picked bugs.
- Contributor guides match the new code.

## 7. `patch` and extra validation

- `monkeypatch` is gone: tests use `@patch.object` and `@patch.dict`, fixtures use `with patch…`.
- 1,224 generated bugs were run against the new tests, and those that survived against the original
  tests too. Iteration 5 had dropped checks the original suite had; they are back, with tests for
  gaps neither suite covered (214 → 229 tests, 100% coverage). About 80 still survive, mostly in
  texts, warning logs and checks that make no difference to the result.
- The original 308 tests run against the new code through an adapter for the old signatures: 302
  pass, and the other 6 test what iteration 5 removed on purpose.
- `docker-compose.yml` no longer looks for the local image on Docker Hub.

## Behaviour changes

- Marshmallow older than 3.18 is not supported.
- Violations within a pair, and topics in `validate-published-contracts`, may be listed in a
  different order.
- An invalid `unknown` value on a Marshmallow 4 schema is an error; it used to count as `RAISE`.
