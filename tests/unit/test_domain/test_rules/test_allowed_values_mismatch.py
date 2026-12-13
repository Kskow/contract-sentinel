from __future__ import annotations

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.allowed_values_mismatch import AllowedValuesMismatchRule
from contract_sentinel.domain.rules.rule import RuleName
from tests.unit.helpers import create_field, create_violation


class TestAllowedValuesMismatchRule:
    def test_returns_violation_when_producer_emits_unaccepted_values(self) -> None:
        producer = create_field("status", allowed_values=["active", "inactive", "deleted"])
        consumer = create_field("status", allowed_values=["active", "inactive"])

        violations = AllowedValuesMismatchRule().check(producer, consumer)

        assert len(violations) == 1
        assert violations[0].to_dict() == {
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
        producer = create_field("status", allowed_values=["active", "inactive"])
        consumer = create_field("status", allowed_values=["active", "inactive", "pending"])

        assert AllowedValuesMismatchRule().check(producer, consumer) == []

    def test_returns_empty_when_values_are_equal(self) -> None:
        field = create_field("status", allowed_values=["active", "inactive"])

        assert AllowedValuesMismatchRule().check(field, field) == []

    def test_returns_violation_when_producer_unconstrained_but_consumer_constrained(self) -> None:
        producer = create_field("status")
        consumer = create_field("status", allowed_values=["active"])

        violations = AllowedValuesMismatchRule().check(producer, consumer)

        assert len(violations) == 1
        assert violations[0].to_dict() == {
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
        producer = create_field("config", "object", allowed_values=[{"mode": "a"}, {"mode": "b"}])
        consumer = create_field("config", "object", allowed_values=[{"mode": "a"}])

        violations = AllowedValuesMismatchRule().check(producer, consumer)

        assert violations[0].message == (
            "Field 'config' Producer can emit [{'mode': 'b'}]"
            " but Consumer does not accept those values."
        )

    def test_returns_empty_when_consumer_has_no_allowed_values(self) -> None:
        producer = create_field("status", allowed_values=["active"])
        consumer = create_field("status")

        assert AllowedValuesMismatchRule().check(producer, consumer) == []

    def test_suggest_fix_when_producer_unconstrained(self) -> None:
        violation = create_violation(
            RuleName.ALLOWED_VALUES_MISMATCH,
            field_path="status",
            producer={"allowed_values": None},
            consumer={"allowed_values": ["active", "inactive"]},
        )

        assert AllowedValuesMismatchRule().suggest_fix(violation) == FixSuggestion(
            producer_suggestion=(
                "Add an allowed-values constraint to field 'status'"
                " whose values are a subset of ['active', 'inactive']."
            ),
            consumer_suggestion="Expand the allowed values for field 'status' to include None.",
        )

    def test_suggest_fix_when_producer_has_constraint(self) -> None:
        violation = create_violation(
            RuleName.ALLOWED_VALUES_MISMATCH,
            field_path="status",
            producer={"allowed_values": ["active", "inactive", "deleted"]},
            consumer={"allowed_values": ["active", "inactive"]},
        )

        assert AllowedValuesMismatchRule().suggest_fix(violation) == FixSuggestion(
            producer_suggestion=(
                "Restrict the allowed values for field 'status' to ['active', 'inactive']."
            ),
            consumer_suggestion=(
                "Expand the allowed values for field 'status'"
                " to include ['active', 'inactive', 'deleted']."
            ),
        )
