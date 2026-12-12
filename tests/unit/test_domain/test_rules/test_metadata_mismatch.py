from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.metadata_mismatch import MetadataMismatchRule
from contract_sentinel.domain.rules.rule import RuleName
from tests.unit.helpers import create_field, create_violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


def _enum_field(name: str = "status", allowed: list | None = None) -> ContractField:
    return create_field(
        name=name,
        type="string",
        metadata={"allowed_values": allowed} if allowed is not None else None,
    )


class TestMetadataMismatchRule:
    def test_returns_violation_per_mismatched_key(self) -> None:
        producer = create_field(metadata={"timezone": "utc"})
        consumer = create_field(metadata={"timezone": "est"})

        violations = MetadataMismatchRule().check(producer, consumer)

        assert len(violations) == 1
        assert violations[0].to_dict() == {
            "rule": "METADATA_KEY_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"timezone": "utc"},
            "consumer": {"timezone": "est"},
            "message": (
                "Field 'field' has mismatched metadata 'timezone':"
                " Producer has 'utc', Consumer expects 'est'."
            ),
        }

    def test_returns_multiple_violations_for_multiple_mismatches(self) -> None:
        producer = create_field(metadata={"timezone": "utc", "encoding": "utf-8"})
        consumer = create_field(metadata={"timezone": "est", "encoding": "ascii"})

        violations = MetadataMismatchRule().check(producer, consumer)

        assert len(violations) == 2
        assert violations[0].to_dict() == {
            "rule": "METADATA_KEY_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"timezone": "utc"},
            "consumer": {"timezone": "est"},
            "message": (
                "Field 'field' has mismatched metadata 'timezone':"
                " Producer has 'utc', Consumer expects 'est'."
            ),
        }
        assert violations[1].to_dict() == {
            "rule": "METADATA_KEY_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"encoding": "utf-8"},
            "consumer": {"encoding": "ascii"},
            "message": (
                "Field 'field' has mismatched metadata 'encoding':"
                " Producer has 'utf-8', Consumer expects 'ascii'."
            ),
        }

    def test_returns_empty_when_metadata_matches(self) -> None:
        f = create_field(metadata={"timezone": "utc"})

        assert MetadataMismatchRule().check(f, f) == []

    def test_returns_violation_when_producer_metadata_absent_consumer_requires_it(self) -> None:
        producer = create_field()
        consumer = create_field(metadata={"timezone": "utc"})

        violations = MetadataMismatchRule().check(producer, consumer)

        assert len(violations) == 1
        assert violations[0].to_dict() == {
            "rule": "METADATA_KEY_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"timezone": None},
            "consumer": {"timezone": "utc"},
            "message": (
                "Field 'field' has mismatched metadata 'timezone':"
                " Producer has 'None', Consumer expects 'utc'."
            ),
        }

    def test_returns_empty_when_consumer_metadata_is_none(self) -> None:
        producer = create_field(metadata={"timezone": "utc"})
        consumer = create_field()

        assert MetadataMismatchRule().check(producer, consumer) == []

    def test_ignores_producer_keys_not_declared_by_consumer(self) -> None:
        producer = create_field(metadata={"timezone": "utc", "encoding": "utf-8"})
        consumer = create_field(metadata={"timezone": "utc"})

        assert MetadataMismatchRule().check(producer, consumer) == []

    def test_returns_empty_when_producer_is_none(self) -> None:
        assert MetadataMismatchRule().check(None, create_field()) == []

    def test_returns_empty_when_consumer_is_none(self) -> None:
        assert MetadataMismatchRule().check(create_field(), None) == []

    def test_allowed_values_returns_violation_when_producer_emits_unaccepted_values(
        self,
    ) -> None:
        producer = _enum_field(allowed=["active", "inactive", "deleted"])
        consumer = _enum_field(allowed=["active", "inactive"])

        violations = MetadataMismatchRule().check(producer, consumer)

        assert len(violations) == 1
        assert violations[0].to_dict() == {
            "rule": "METADATA_ALLOWED_VALUES_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "status",
            "producer": {"allowed_values": ["active", "inactive", "deleted"]},
            "consumer": {"allowed_values": ["active", "inactive"]},
            "message": (
                "Field 'status' Producer can emit ['deleted']"
                " but Consumer does not accept those values."
            ),
        }

    def test_allowed_values_returns_empty_when_producer_values_are_subset_of_consumer(self) -> None:
        producer = _enum_field(allowed=["active", "inactive"])
        consumer = _enum_field(allowed=["active", "inactive", "pending"])

        assert MetadataMismatchRule().check(producer, consumer) == []

    def test_allowed_values_returns_empty_when_values_are_equal(self) -> None:
        f = _enum_field(allowed=["active", "inactive"])

        assert MetadataMismatchRule().check(f, f) == []

    def test_allowed_values_returns_violation_when_producer_unconstrained_but_consumer_constrained(
        self,
    ) -> None:
        producer = create_field(name="status")
        consumer = _enum_field(allowed=["active"])

        violations = MetadataMismatchRule().check(producer, consumer)

        assert len(violations) == 1
        assert violations[0].to_dict() == {
            "rule": "METADATA_ALLOWED_VALUES_MISMATCH",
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

    def test_allowed_values_returns_empty_when_consumer_has_no_allowed_values(self) -> None:
        producer = _enum_field(allowed=["active"])
        consumer = create_field(name="status")

        assert MetadataMismatchRule().check(producer, consumer) == []

    def test_suggest_fix_allowed_values_when_producer_unconstrained(self) -> None:
        violation = create_violation(
            RuleName.METADATA_ALLOWED_VALUES_MISMATCH,
            field_path="status",
            producer={"allowed_values": None},
            consumer={"allowed_values": ["active", "inactive"]},
        )

        assert MetadataMismatchRule().suggest_fix(violation) == FixSuggestion(
            producer_suggestion=(
                "Add an allowed-values constraint to field 'status'"
                " whose values are a subset of ['active', 'inactive']."
            ),
            consumer_suggestion=("Expand the allowed values for field 'status' to include None."),
        )

    def test_suggest_fix_allowed_values_when_producer_has_constraint(self) -> None:
        violation = create_violation(
            RuleName.METADATA_ALLOWED_VALUES_MISMATCH,
            field_path="status",
            producer={"allowed_values": ["active", "inactive", "deleted"]},
            consumer={"allowed_values": ["active", "inactive"]},
        )

        assert MetadataMismatchRule().suggest_fix(violation) == FixSuggestion(
            producer_suggestion=(
                "Restrict the allowed values for field 'status' to ['active', 'inactive']."
            ),
            consumer_suggestion=(
                "Expand the allowed values for field 'status'"
                " to include ['active', 'inactive', 'deleted']."
            ),
        )

    def test_suggest_fix_key_mismatch(self) -> None:
        violation = create_violation(
            RuleName.METADATA_KEY_MISMATCH,
            field_path="tags",
            producer={"item_type": "integer"},
            consumer={"item_type": "string"},
        )

        assert MetadataMismatchRule().suggest_fix(violation) == FixSuggestion(
            producer_suggestion="Change metadata 'item_type' on field 'tags' to 'string'.",
            consumer_suggestion="Change metadata 'item_type' on field 'tags' to 'integer'.",
        )
