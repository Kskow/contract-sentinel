from contract_sentinel.domain.rules.nullability_mismatch import check_nullability_mismatch
from tests.unit.helpers import create_field


class TestNullabilityMismatch:
    def test_returns_violation_when_producer_allows_none_consumer_does_not(self) -> None:
        producer = create_field(is_nullable=True)
        consumer = create_field(is_nullable=False)

        violation = check_nullability_mismatch("field", producer, consumer)

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "NULLABILITY_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"is_nullable": True},
            "consumer": {"is_nullable": False},
            "message": "Field 'field' allows null in Producer but Consumer expects a value.",
        }

    def test_returns_empty_when_both_allow_none(self) -> None:
        f = create_field(is_nullable=True)

        assert check_nullability_mismatch("field", f, f) is None

    def test_returns_empty_when_neither_allows_none(self) -> None:
        f = create_field(is_nullable=False)

        assert check_nullability_mismatch("field", f, f) is None

    def test_returns_empty_when_consumer_allows_none_but_producer_does_not(self) -> None:
        # Safe direction: consumer is more permissive.
        producer = create_field(is_nullable=False)
        consumer = create_field(is_nullable=True)

        assert check_nullability_mismatch("field", producer, consumer) is None

    def test_violation_carries_fix_for_each_side(self) -> None:
        violation = check_nullability_mismatch(
            "age", create_field(is_nullable=True), create_field(is_nullable=False)
        )

        assert violation is not None
        assert violation.producer_fix == "Remove the nullable constraint from field 'age'."
        assert violation.consumer_fix == "Mark field 'age' as nullable."
