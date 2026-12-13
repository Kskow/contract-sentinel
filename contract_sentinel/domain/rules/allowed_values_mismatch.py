from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.rule import Rule, RuleName
from contract_sentinel.domain.rules.violation import Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


class AllowedValuesMismatchRule(Rule):
    """Fails when the producer can emit a value outside the consumer's allowed values.

    Consumer-driven: a producer restriction the consumer doesn't declare is ignored.
    """

    def check(self, producer: ContractField, consumer: ContractField) -> list[Violation]:
        if consumer.allowed_values is None:
            return []

        field_path = producer.name
        if producer.allowed_values is None:
            return [
                Violation(
                    rule=RuleName.ALLOWED_VALUES_MISMATCH,
                    severity="CRITICAL",
                    field_path=field_path,
                    producer={"allowed_values": None},
                    consumer={"allowed_values": consumer.allowed_values},
                    message=(
                        f"Field '{field_path}' Producer has no allowed-values constraint"
                        " but Consumer restricts accepted values"
                        " — Producer may emit values Consumer will reject."
                    ),
                )
            ]

        # A membership check rather than set difference: OneOf choices may be unhashable.
        unexpected = [
            value for value in producer.allowed_values if value not in consumer.allowed_values
        ]
        if not unexpected:
            return []

        return [
            Violation(
                rule=RuleName.ALLOWED_VALUES_MISMATCH,
                severity="CRITICAL",
                field_path=field_path,
                producer={"allowed_values": producer.allowed_values},
                consumer={"allowed_values": consumer.allowed_values},
                message=(
                    f"Field '{field_path}' Producer can emit {sorted(unexpected, key=str)!r}"
                    " but Consumer does not accept those values."
                ),
            )
        ]

    def suggest_fix(self, violation: Violation) -> FixSuggestion | None:
        path = violation.field_path
        producer_values = violation.producer["allowed_values"]
        consumer_values = violation.consumer["allowed_values"]
        if producer_values is None:
            producer_instruction = (
                f"Add an allowed-values constraint to field '{path}'"
                f" whose values are a subset of {consumer_values}."
            )
        else:
            producer_instruction = (
                f"Restrict the allowed values for field '{path}' to {consumer_values}."
            )
        return FixSuggestion(
            producer_suggestion=producer_instruction,
            consumer_suggestion=(
                f"Expand the allowed values for field '{path}' to include {producer_values}."
            ),
        )
