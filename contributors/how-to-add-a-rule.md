# How to add a validation rule

A rule is a pure function in `contract_sentinel/domain/rules/` that returns a `Violation` or `None`.
No I/O, no SDK imports.

## 1. Write the rule

`contract_sentinel/domain/rules/<rule_name>.py`:

```python
from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


def check_my_new(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    # field_path comes from the engine, e.g. "address.city", "tags[]" or "scores{}".
    if ...:  # compatible
        return None
    return Violation(
        rule=RuleName.MY_NEW_RULE,
        severity=Severity.CRITICAL,
        field_path=field_path,
        producer={...},   # only what this rule looks at
        consumer={...},
        message=f"Field '{field_path}' ...",
        producer_fix="...",
        consumer_fix="...",
    )
```

`CRITICAL` means the consumer will fail at runtime: fill in both fixes, which `--how-to-fix` prints
as-is. `WARNING` is a smell: leave the fixes empty.

## 2. Register it

- Add `MY_NEW_RULE = "MY_NEW_RULE"` to `RuleName` in `rules/rule.py`.
- Append `check_my_new` to `MATCHED_FIELD_RULES` in `rules/engine.py`. The engine runs that list for
  every field both sides declare.

Fields only one side declares never reach that list: `check_missing_field` (consumer-only) and
`check_undeclared_field` (producer-only) are called directly in `_validate_properties`. Wire a
one-sided rule the same way.

## 3. Test it

`tests/unit/test_domain/test_rules/test_<rule_name>.py`, one class, fields built with
`create_field()` from `tests/helpers.py`. Assert the whole `Violation` (fix texts included) when it
fires, and `None` when it doesn't:

```python
class TestCheckMyNew:
    def test_returns_violation_when_condition_is_met(self) -> None:
        violation = check_my_new("field", create_field(...), create_field(...))

        assert violation == Violation(rule=RuleName.MY_NEW_RULE, ...)

    def test_returns_none_when_compatible(self) -> None:
        assert check_my_new("field", create_field(...), create_field(...)) is None
```

Then run `just check`.
