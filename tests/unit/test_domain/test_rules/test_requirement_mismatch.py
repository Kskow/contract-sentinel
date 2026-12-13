from contract_sentinel.domain.rules.requirement_mismatch import RequirementMismatchRule
from tests.unit.helpers import create_field


class TestRequirementMismatchRule:
    def test_returns_violation_when_producer_optional_consumer_required_no_default(self) -> None:
        producer = create_field(is_required=False)
        consumer = create_field(is_required=True)

        violation = RequirementMismatchRule().check("field", producer, consumer)

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "REQUIREMENT_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"is_required": False},
            "consumer": {"is_required": True},
            "message": "Field 'field' is optional in Producer but required in Consumer.",
        }

    def test_returns_empty_when_both_required(self) -> None:
        f = create_field(is_required=True)

        assert RequirementMismatchRule().check("field", f, f) is None

    def test_violation_carries_fix_for_each_side(self) -> None:
        violation = RequirementMismatchRule().check(
            "status", create_field(is_required=False), create_field(is_required=True)
        )

        assert violation is not None
        assert violation.producer_fix == "Mark field 'status' as required."
        assert violation.consumer_fix == (
            "Add a 'load_default' to field 'status', or mark it as not required."
        )
