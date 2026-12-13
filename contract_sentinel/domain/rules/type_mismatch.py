from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.rule import Rule, RuleName
from contract_sentinel.domain.rules.violation import Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


# (producer type, consumer type) pairs that differ but are safe on the wire: every JSON integer
# is a valid number. The reverse is not — an integer consumer rejects or truncates 1.5.
_COMPATIBLE_TYPES = {("integer", "number")}


class TypeMismatchRule(Rule):
    """Fails when the consumer cannot read the type the producer sends."""

    def check(
        self, field_path: str, producer: ContractField, consumer: ContractField
    ) -> list[Violation]:
        if producer.type == consumer.type or (producer.type, consumer.type) in _COMPATIBLE_TYPES:
            return []

        return [
            Violation(
                rule=RuleName.TYPE_MISMATCH,
                severity="CRITICAL",
                field_path=field_path,
                producer={"type": producer.type},
                consumer={"type": consumer.type},
                message=(
                    f"Field '{field_path}' is a '{producer.type}' in Producer"
                    f" but Consumer expects a '{consumer.type}'."
                ),
            )
        ]

    def suggest_fix(self, violation: Violation) -> FixSuggestion | None:
        path = violation.field_path
        return FixSuggestion(
            producer_suggestion=(
                f"Change the type of field '{path}'"
                f" from '{violation.producer['type']}' to '{violation.consumer['type']}'."
            ),
            consumer_suggestion=(
                f"Change the type of field '{path}'"
                f" from '{violation.consumer['type']}' to '{violation.producer['type']}'."
            ),
        )
