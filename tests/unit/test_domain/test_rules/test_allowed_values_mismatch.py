from __future__ import annotations

from contract_sentinel.domain.rules.allowed_values_mismatch import AllowedValuesMismatchRule
from tests.unit.helpers import create_field


class TestAllowedValuesMismatchRule:
    def test_returns_violation_when_producer_emits_unaccepted_values(self) -> None:
        producer = create_field(allowed_values=["active", "inactive", "deleted"])
        consumer = create_field(allowed_values=["active", "inactive"])

        violation = AllowedValuesMismatchRule().check("status", producer, consumer)

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "ALLOWED_VALUES_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "status",
            "producer": {"allowed_values": ["active", "inactive", "deleted"]},
            "consumer": {"allowed_values": ["active", "inactive"]},
            "message": (
                "Field 'status' Producer can emit ['deleted']"
                " but Consumer does not accept those values."
            ),
        }

    def test_returns_empty_when_producer_values_are_subset_of_consumer(self) -> None:
        producer = create_field(allowed_values=["active", "inactive"])
        consumer = create_field(allowed_values=["active", "inactive", "pending"])

        assert AllowedValuesMismatchRule().check("status", producer, consumer) is None

    def test_returns_empty_when_values_are_equal(self) -> None:
        field = create_field(allowed_values=["active", "inactive"])

        assert AllowedValuesMismatchRule().check("status", field, field) is None

    def test_returns_violation_when_producer_unconstrained_but_consumer_constrained(self) -> None:
        producer = create_field()
        consumer = create_field(allowed_values=["active"])

        violation = AllowedValuesMismatchRule().check("status", producer, consumer)

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "ALLOWED_VALUES_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "status",
            "producer": {"allowed_values": None},
            "consumer": {"allowed_values": ["active"]},
            "message": (
                "Field 'status' Producer has no allowed-values constraint"
                " but Consumer restricts accepted values"
                " — Producer may emit values Consumer will reject."
            ),
        }

    def test_handles_unhashable_allowed_values(self) -> None:
        producer = create_field("object", allowed_values=[{"mode": "a"}, {"mode": "b"}])
        consumer = create_field("object", allowed_values=[{"mode": "a"}])

        violation = AllowedValuesMismatchRule().check("config", producer, consumer)

        assert violation is not None
        assert violation.message == (
            "Field 'config' Producer can emit [{'mode': 'b'}]"
            " but Consumer does not accept those values."
        )

    def test_returns_empty_when_consumer_has_no_allowed_values(self) -> None:
        producer = create_field(allowed_values=["active"])
        consumer = create_field()

        assert AllowedValuesMismatchRule().check("status", producer, consumer) is None

    def test_fix_when_producer_is_unconstrained(self) -> None:
        violation = AllowedValuesMismatchRule().check(
            "status", create_field(), create_field(allowed_values=["active", "inactive"])
        )

        assert violation is not None
        assert violation.producer_fix == (
            "Add an allowed-values constraint to field 'status'"
            " whose values are a subset of ['active', 'inactive']."
        )
        assert violation.consumer_fix == (
            "Remove the allowed-values constraint from field 'status'."
        )

    def test_fix_when_producer_emits_unaccepted_values(self) -> None:
        violation = AllowedValuesMismatchRule().check(
            "status",
            create_field(allowed_values=["active", "inactive", "deleted"]),
            create_field(allowed_values=["active", "inactive"]),
        )

        assert violation is not None
        assert violation.producer_fix == (
            "Restrict the allowed values for field 'status' to ['active', 'inactive']."
        )
        assert violation.consumer_fix == (
            "Expand the allowed values for field 'status'"
            " to include ['active', 'inactive', 'deleted']."
        )
