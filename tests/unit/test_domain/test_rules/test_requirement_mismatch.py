import pytest

from contract_sentinel.domain.rules.requirement_mismatch import check_requirement_mismatch
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from tests.unit.helpers import create_field


class TestRequirementMismatch:
    def test_returns_violation_when_producer_optional_and_consumer_required(self) -> None:
        violation = check_requirement_mismatch(
            "status", create_field(is_required=False), create_field(is_required=True)
        )

        assert violation == Violation(
            rule=RuleName.REQUIREMENT_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="status",
            producer={"is_required": False},
            consumer={"is_required": True},
            message="Field 'status' is optional in Producer but required in Consumer.",
            producer_fix="Mark field 'status' as required.",
            consumer_fix="Give field 'status' a default value, or mark it as not required.",
        )

    @pytest.mark.parametrize(
        ("producer_required", "consumer_required"), [(True, True), (False, False), (True, False)]
    )
    def test_returns_none_when_consumer_needs_no_more_than_producer_sends(
        self, producer_required: bool, consumer_required: bool
    ) -> None:
        producer = create_field(is_required=producer_required)
        consumer = create_field(is_required=consumer_required)

        assert check_requirement_mismatch("status", producer, consumer) is None
