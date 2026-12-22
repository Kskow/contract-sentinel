from contract_sentinel.domain.rules.nullability_mismatch import check_nullability_mismatch
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractField, FieldType

_NULLABLE = ContractField(FieldType.STRING, is_nullable=True)
_NOT_NULLABLE = ContractField(FieldType.STRING)


class TestCheckNullabilityMismatch:
    def test_fails_when_only_producer_allows_null(self) -> None:
        assert check_nullability_mismatch("age", _NULLABLE, _NOT_NULLABLE) == Violation(
            rule=RuleName.NULLABILITY_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="age",
            message="Field 'age' allows null in Producer but Consumer expects a value.",
            producer_fix="Remove the nullable constraint from field 'age'.",
            consumer_fix="Mark field 'age' as nullable.",
        )

    def test_passes_when_consumer_allows_null(self) -> None:
        assert check_nullability_mismatch("age", _NULLABLE, _NULLABLE) is None

    def test_passes_when_producer_does_not_send_null(self) -> None:
        assert check_nullability_mismatch("age", _NOT_NULLABLE, _NOT_NULLABLE) is None
