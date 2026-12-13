from __future__ import annotations

import pytest

from contract_sentinel.domain.rules.allowed_values_mismatch import check_allowed_values_mismatch
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import FieldType
from tests.helpers import create_field


class TestAllowedValuesMismatch:
    def test_returns_violation_when_producer_emits_unaccepted_values(self) -> None:
        producer = create_field(allowed_values=["active", "inactive", "deleted"])
        consumer = create_field(allowed_values=["active", "inactive"])

        violation = check_allowed_values_mismatch("status", producer, consumer)

        assert violation == Violation(
            rule=RuleName.ALLOWED_VALUES_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="status",
            producer={"allowed_values": ["active", "inactive", "deleted"]},
            consumer={"allowed_values": ["active", "inactive"]},
            message=(
                "Field 'status' Producer can emit ['deleted']"
                " but Consumer does not accept those values."
            ),
            producer_fix=(
                "Restrict the allowed values for field 'status' to ['active', 'inactive']."
            ),
            consumer_fix=(
                "Expand the allowed values for field 'status'"
                " to include ['active', 'inactive', 'deleted']."
            ),
        )

    def test_returns_violation_when_producer_unconstrained_but_consumer_constrained(self) -> None:
        violation = check_allowed_values_mismatch(
            "status", create_field(), create_field(allowed_values=["active"])
        )

        assert violation == Violation(
            rule=RuleName.ALLOWED_VALUES_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="status",
            producer={"allowed_values": None},
            consumer={"allowed_values": ["active"]},
            message=(
                "Field 'status' Producer has no allowed-values constraint"
                " but Consumer restricts accepted values"
                " — Producer may emit values Consumer will reject."
            ),
            producer_fix=(
                "Add an allowed-values constraint to field 'status'"
                " whose values are a subset of ['active']."
            ),
            consumer_fix="Remove the allowed-values constraint from field 'status'.",
        )

    def test_handles_unhashable_allowed_values(self) -> None:
        producer = create_field(FieldType.OBJECT, allowed_values=[{"mode": "a"}, {"mode": "b"}])
        consumer = create_field(FieldType.OBJECT, allowed_values=[{"mode": "a"}])

        violation = check_allowed_values_mismatch("config", producer, consumer)

        assert violation is not None
        assert violation.message == (
            "Field 'config' Producer can emit [{'mode': 'b'}]"
            " but Consumer does not accept those values."
        )

    @pytest.mark.parametrize(
        ("producer_values", "consumer_values"),
        [
            (["active"], ["active", "pending"]),
            (["active", "inactive"], ["active", "inactive"]),
            (["active"], None),
            (None, None),
        ],
    )
    def test_returns_none_when_consumer_accepts_every_value_producer_can_emit(
        self, producer_values: list[str] | None, consumer_values: list[str] | None
    ) -> None:
        producer = create_field(allowed_values=producer_values)
        consumer = create_field(allowed_values=consumer_values)

        assert check_allowed_values_mismatch("status", producer, consumer) is None
