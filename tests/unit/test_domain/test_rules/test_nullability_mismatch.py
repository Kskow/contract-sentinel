import pytest

from contract_sentinel.domain.rules.nullability_mismatch import check_nullability_mismatch
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from tests.unit.helpers import create_field


class TestNullabilityMismatch:
    def test_returns_violation_when_producer_allows_null_and_consumer_does_not(self) -> None:
        violation = check_nullability_mismatch(
            "age", create_field(is_nullable=True), create_field(is_nullable=False)
        )

        assert violation == Violation(
            rule=RuleName.NULLABILITY_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="age",
            producer={"is_nullable": True},
            consumer={"is_nullable": False},
            message="Field 'age' allows null in Producer but Consumer expects a value.",
            producer_fix="Remove the nullable constraint from field 'age'.",
            consumer_fix="Mark field 'age' as nullable.",
        )

    @pytest.mark.parametrize(
        ("producer_nullable", "consumer_nullable"), [(True, True), (False, False), (False, True)]
    )
    def test_returns_none_when_consumer_accepts_what_producer_sends(
        self, producer_nullable: bool, consumer_nullable: bool
    ) -> None:
        producer = create_field(is_nullable=producer_nullable)
        consumer = create_field(is_nullable=consumer_nullable)

        assert check_nullability_mismatch("age", producer, consumer) is None
