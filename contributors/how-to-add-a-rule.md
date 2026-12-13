# How to Add a New Validation Rule

## Overview

Rules live in `contract_sentinel/domain/rules/`. Each rule is a plain function `check_<rule_name>(...)` that returns a `Violation` (with its fix instructions) or `None`. Rules are pure domain logic — no I/O, no cloud SDK imports.

---

## 1. Create the Rule File

**File:** `contract_sentinel/domain/rules/<rule_name>.py`

Write a function taking `(field_path, producer, consumer)`. It only receives fields declared by both sides, so neither field is ever `None`.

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
    # field_path is built by the engine, e.g. "address.city", "tags[]" or "scores{}".
    # ... return None when the pair is compatible
    return Violation(
        rule=RuleName.MY_NEW_RULE,
        severity=Severity.CRITICAL,   # or Severity.WARNING
        field_path=field_path,
        producer={...},               # only the fields relevant to this rule
        consumer={...},
        message=f"Field '{field_path}' ...",
        producer_fix=f"...",          # copy-paste instruction for the producer team
        consumer_fix=f"...",          # copy-paste instruction for the consumer team
    )
```

**Severity guide:**
- `CRITICAL` — a consumer will fail at runtime if not fixed; fill in `producer_fix` and `consumer_fix`.
- `WARNING` — a schema smell or best-practice issue; leave both fixes empty.

---

## 2. Add the Name to `RuleName`

**File:** `contract_sentinel/domain/rules/rule.py`

```python
class RuleName(StrEnum):
    ...
    MY_NEW_RULE = "MY_NEW_RULE"
```

---

## 3. Register the Rule in the Engine

**File:** `contract_sentinel/domain/rules/engine.py`

Append the function to `MATCHED_FIELD_RULES`. The engine calls each function in this list for every field declared by both the producer and the consumer.

```python
from contract_sentinel.domain.rules.my_new import check_my_new

MATCHED_FIELD_RULES: list[MatchedFieldRule] = [
    check_type_mismatch,
    ...
    check_my_new,   # add here
]
```

Fields declared by only one side never reach `MATCHED_FIELD_RULES`. Consumer-only fields go to `check_missing_field` and producer-only fields go to `check_undeclared_field`; both have their own signatures and are called directly in `_validate_properties`. A rule for one-sided fields should follow the same pattern.

Fix suggestions need no registration — `--how-to-fix` reads `producer_fix` / `consumer_fix` straight from each CRITICAL violation.

---

## 4. Write Unit Tests

**File:** `tests/unit/test_domain/test_rules/test_<rule_name>.py`

Use `create_field()` from `tests/unit/helpers.py`. Group cases in a single class.

| Case | What to assert |
|---|---|
| Violation fires when condition is met | `violation is not None`; assert the full `to_dict()` snapshot |
| No violation when condition is not met | `violation is None` |
| Fix instructions | `violation.producer_fix` / `violation.consumer_fix` (CRITICAL only) |

```python
from contract_sentinel.domain.rules.my_new import check_my_new
from tests.unit.helpers import create_field


class TestCheckMyNew:
    def test_returns_violation_when_condition_is_met(self) -> None:
        violation = check_my_new("field", create_field(...), create_field(...))

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "MY_NEW_RULE",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {...},
            "consumer": {...},
            "message": "...",
        }

    def test_returns_none_when_no_violation(self) -> None:
        ...

    def test_violation_carries_fix_for_each_side(self) -> None:
        ...
```

---

## Checklist

- [ ] `contract_sentinel/domain/rules/rule.py` — `RuleName.MY_NEW_RULE` added to the enum
- [ ] `contract_sentinel/domain/rules/<rule_name>.py` — `check_my_new` function (with fix texts for CRITICAL)
- [ ] `contract_sentinel/domain/rules/engine.py` — function added to `MATCHED_FIELD_RULES` (or wired directly for one-sided rules)
- [ ] `tests/unit/test_domain/test_rules/test_<rule_name>.py` — rule unit tests
- [ ] `just check` passes
