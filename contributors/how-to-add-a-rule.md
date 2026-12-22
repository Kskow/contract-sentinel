# How to add a validation rule

A rule is a pure function in `contract_warden/domain/rules/` that returns a `Violation` or `None`.
No I/O, no SDK imports.

## 1. Write the rule

`contract_warden/domain/rules/<rule_name>.py`:

```python
from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.violation import Severity, Violation
from contract_warden.domain.schema import ContractField


def check_my_new_rule(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    # field_path comes from the engine, e.g. "address.city", "tags[]" or "scores{}".
    if ...:  # compatible
        return None
    return Violation(
        rule=RuleName.MY_NEW_RULE,
        severity=Severity.CRITICAL,
        field_path=field_path,
        message=f"Field '{field_path}' ...",
    )
```

`CRITICAL` means the consumer will fail at runtime. `WARNING` is a smell.

## 2. Register it

- Add `MY_NEW_RULE = "MY_NEW_RULE"` to `RuleName` in `rules/rule.py`.
- Append `check_my_new_rule` to `MATCHED_FIELD_RULES` in `rules/engine.py`. The engine runs that list
  for every field both sides declare.

Fields only one side declares never reach that list: `check_missing_field` (consumer-only) and
`check_undeclared_field` (producer-only) are called directly in `_compare_properties`. Wire a
one-sided rule the same way.

The report prints a safe plan with every `CRITICAL` violation: by default, the side that didn't change
goes first. If your rule can only be fixed with a new field, add it to `get_safe_plan` in
`rules/safe_plan.py`.

## 3. Test it

`tests/unit/test_domain/test_rules/test_<rule_name>.py`, one class. Assert the whole `Violation`
when it fires, and `None` when it doesn't. Add the rule to
`test_runs_every_rule_on_a_field_both_sides_declare` in `test_engine.py`.

```python
class TestCheckMyNewRule:
    def test_fails_when_condition_is_met(self) -> None:
        producer = ContractField(FieldType.STRING, ...)
        consumer = ContractField(FieldType.STRING, ...)

        assert check_my_new_rule("field", producer, consumer) == Violation(
            rule=RuleName.MY_NEW_RULE, ...
        )
```

Then run `just check`.
