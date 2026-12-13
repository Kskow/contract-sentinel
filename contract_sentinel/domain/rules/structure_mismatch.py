from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.rule import Rule, RuleName
from contract_sentinel.domain.rules.violation import Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField

# Object shapes from least to most constrained.
_SHAPE_STRICTNESS = {"open_map": 0, "typed_map": 1, "fixed_schema": 2}
_SHAPE_LABELS = {
    "open_map": "an open map",
    "typed_map": "a typed map",
    "fixed_schema": "a fixed-schema object",
}


class StructureMismatchRule(Rule):
    """Fails when the producer's object is less constrained than the consumer's.

    An open map (``Dict()``) can send anything, a typed map (``Dict(values=…)``) only checks
    values, and a fixed-schema object (``Nested``) checks every property. A fixed-schema producer
    against a typed-map consumer is not a violation here — the engine checks each producer
    property against the consumer's map value instead.
    """

    def check(self, producer: ContractField, consumer: ContractField) -> list[Violation]:
        if producer.type != "object" or consumer.type != "object":
            return []
        producer_shape = _shape(producer)
        consumer_shape = _shape(consumer)
        if _SHAPE_STRICTNESS[producer_shape] >= _SHAPE_STRICTNESS[consumer_shape]:
            return []

        field_path = producer.name
        return [
            Violation(
                rule=RuleName.STRUCTURE_MISMATCH,
                severity="CRITICAL",
                field_path=field_path,
                producer={"structure": producer_shape},
                consumer={"structure": consumer_shape},
                message=(
                    f"Field '{field_path}' is {_SHAPE_LABELS[producer_shape]} in Producer"
                    f" but Consumer expects {_SHAPE_LABELS[consumer_shape]}."
                ),
            )
        ]

    def suggest_fix(self, violation: Violation) -> FixSuggestion | None:
        path = violation.field_path
        producer_label = _SHAPE_LABELS[violation.producer["structure"]]
        consumer_label = _SHAPE_LABELS[violation.consumer["structure"]]
        return FixSuggestion(
            producer_suggestion=f"Change field '{path}' to {consumer_label}.",
            consumer_suggestion=f"Change field '{path}' to {producer_label}.",
        )


def _shape(field: ContractField) -> str:
    if field.fields is not None:
        return "fixed_schema"
    if field.values is not None:
        return "typed_map"
    return "open_map"
