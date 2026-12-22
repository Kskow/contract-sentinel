from contract_sentinel.domain.rules.requirement_mismatch import check_requirement_mismatch
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractField, FieldType

_REQUIRED = ContractField(FieldType.STRING, is_required=True)
_OPTIONAL = ContractField(FieldType.STRING)


class TestCheckRequirementMismatch:
    def test_fails_when_only_consumer_requires_the_field(self) -> None:
        assert check_requirement_mismatch("status", _OPTIONAL, _REQUIRED) == Violation(
            rule=RuleName.REQUIREMENT_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="status",
            message="Field 'status' is optional in Producer but required in Consumer.",
            producer_fix="Mark field 'status' as required.",
            consumer_fix="Give field 'status' a default value, or mark it as not required.",
        )

    def test_passes_when_producer_always_sends_the_field(self) -> None:
        assert check_requirement_mismatch("status", _REQUIRED, _REQUIRED) is None

    def test_passes_when_consumer_does_not_require_the_field(self) -> None:
        assert check_requirement_mismatch("status", _OPTIONAL, _OPTIONAL) is None
