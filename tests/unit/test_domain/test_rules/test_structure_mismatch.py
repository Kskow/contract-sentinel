import pytest

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.structure_mismatch import StructureMismatchRule
from contract_sentinel.domain.schema import MAP_VALUE_NAME, ContractField
from tests.unit.helpers import create_element, create_field, create_violation


def _open_map() -> ContractField:
    return create_field("payload", "object")


def _typed_map() -> ContractField:
    return create_field("payload", "object", values=create_element("integer", name=MAP_VALUE_NAME))


def _fixed_schema() -> ContractField:
    return create_field("payload", "object", fields=[create_field("id")])


class TestStructureMismatchRule:
    def test_returns_violation_when_producer_is_open_map_and_consumer_has_fixed_schema(
        self,
    ) -> None:
        violations = StructureMismatchRule().check(_open_map(), _fixed_schema())

        assert len(violations) == 1
        assert violations[0].to_dict() == {
            "rule": "STRUCTURE_MISMATCH",
            "severity": "CRITICAL",
            "field_path": "payload",
            "producer": {"structure": "open_map"},
            "consumer": {"structure": "fixed_schema"},
            "message": (
                "Field 'payload' is an open map in Producer"
                " but Consumer expects a fixed-schema object."
            ),
        }

    @pytest.mark.parametrize(
        ("producer", "consumer", "producer_shape", "consumer_shape"),
        [
            (_typed_map(), _fixed_schema(), "typed_map", "fixed_schema"),
            (_open_map(), _typed_map(), "open_map", "typed_map"),
        ],
    )
    def test_returns_violation_when_producer_is_less_constrained_than_consumer(
        self,
        producer: ContractField,
        consumer: ContractField,
        producer_shape: str,
        consumer_shape: str,
    ) -> None:
        violations = StructureMismatchRule().check(producer, consumer)

        assert [(v.producer, v.consumer) for v in violations] == [
            ({"structure": producer_shape}, {"structure": consumer_shape})
        ]

    @pytest.mark.parametrize(
        ("producer", "consumer"),
        [
            (_fixed_schema(), _open_map()),
            (_fixed_schema(), _typed_map()),
            (_typed_map(), _open_map()),
            (_fixed_schema(), _fixed_schema()),
            (_typed_map(), _typed_map()),
            (_open_map(), _open_map()),
        ],
    )
    def test_returns_empty_when_producer_is_at_least_as_constrained_as_consumer(
        self, producer: ContractField, consumer: ContractField
    ) -> None:
        assert StructureMismatchRule().check(producer, consumer) == []

    def test_returns_empty_when_types_are_not_both_object(self) -> None:
        producer = create_field("payload", "object")
        consumer = create_field("payload", "array", items=create_element())

        assert StructureMismatchRule().check(producer, consumer) == []

    def test_suggest_fix_returns_structure_instructions(self) -> None:
        violation = create_violation(
            RuleName.STRUCTURE_MISMATCH,
            field_path="payload",
            producer={"structure": "open_map"},
            consumer={"structure": "fixed_schema"},
        )

        assert StructureMismatchRule().suggest_fix(violation) == FixSuggestion(
            producer_suggestion="Change field 'payload' to a fixed-schema object.",
            consumer_suggestion="Change field 'payload' to an open map.",
        )
