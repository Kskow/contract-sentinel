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
    def test_returns_violation_when_item_type_differs(self) -> None:
        producer = create_field(type="array", metadata={"item_type": "integer"})
        consumer = create_field(type="array", metadata={"item_type": "string"})

        violations = MetadataMismatchRule().check(producer, consumer)

        assert len(violations) == 1
        assert violations[0].to_dict() == {
            "rule": "METADATA_KEY_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"item_type": "integer"},
            "consumer": {"item_type": "string"},
            "message": (
                "Field 'field' has mismatched metadata 'item_type':"
                " Producer has 'integer', Consumer expects 'string'."
            ),
        }

    def test_returns_violation_per_mismatched_key(self) -> None:
        producer = create_field(
            type="object", metadata={"key_type": "string", "value_type": "integer"}
        )
        consumer = create_field(
            type="object", metadata={"key_type": "integer", "value_type": "string"}
        )

        violations = MetadataMismatchRule().check(producer, consumer)

        assert [violation.consumer for violation in violations] == [
            {"key_type": "integer"},
            {"value_type": "string"},
        ]

    def test_returns_empty_when_metadata_matches(self) -> None:
        field = create_field(type="array", metadata={"item_type": "string"})

        assert MetadataMismatchRule().check(field, field) == []

    def test_returns_violation_when_producer_metadata_absent_consumer_requires_it(self) -> None:
        producer = create_field(type="array")
        consumer = create_field(type="array", metadata={"item_type": "string"})

        violations = MetadataMismatchRule().check(producer, consumer)

        assert len(violations) == 1
        assert violations[0].to_dict() == {
            "rule": "METADATA_KEY_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"item_type": None},
            "consumer": {"item_type": "string"},
            "message": (
                "Field 'field' has mismatched metadata 'item_type':"
                " Producer has 'None', Consumer expects 'string'."
            ),
        }

    def test_returns_empty_when_consumer_metadata_is_none(self) -> None:
        producer = create_field(type="array", metadata={"item_type": "string"})
        consumer = create_field(type="array")

        assert MetadataMismatchRule().check(producer, consumer) == []

    def test_ignores_producer_keys_not_declared_by_consumer(self) -> None:
        producer = create_field(
            type="object", metadata={"key_type": "string", "value_type": "integer"}
        )
        consumer = create_field(type="object", metadata={"key_type": "string"})

        assert MetadataMismatchRule().check(producer, consumer) == []

    def test_ignores_unknown_keys_left_in_contracts_published_by_older_versions(self) -> None:
        producer = create_field()
        consumer = create_field(metadata={"format": "uuid", "min_length": 1})

        assert MetadataMismatchRule().check(producer, consumer) == []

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
