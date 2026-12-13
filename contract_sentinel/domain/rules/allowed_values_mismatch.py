from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import Rule, RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


class AllowedValuesMismatchRule(Rule):
    """Fails when the producer can emit a value outside the consumer's allowed values.

    Consumer-driven: a producer restriction the consumer doesn't declare is ignored.
    """

    def check(
        self, field_path: str, producer: ContractField, consumer: ContractField
    ) -> Violation | None:
        if consumer.allowed_values is None:
            return None

        if producer.allowed_values is None:
            return Violation(
                rule=RuleName.ALLOWED_VALUES_MISMATCH,
                severity=Severity.CRITICAL,
                field_path=field_path,
                producer={"allowed_values": None},
                consumer={"allowed_values": consumer.allowed_values},
                message=(
                    f"Field '{field_path}' Producer has no allowed-values constraint"
                    " but Consumer restricts accepted values"
                    " — Producer may emit values Consumer will reject."
                ),
                producer_fix=(
                    f"Add an allowed-values constraint to field '{field_path}'"
                    f" whose values are a subset of {consumer.allowed_values}."
                ),
                consumer_fix=f"Remove the allowed-values constraint from field '{field_path}'.",
            )

        # A membership check rather than set difference: OneOf choices may be unhashable.
        unexpected = [
            value for value in producer.allowed_values if value not in consumer.allowed_values
        ]
        if not unexpected:
            return None

        return Violation(
            rule=RuleName.ALLOWED_VALUES_MISMATCH,
            severity=Severity.CRITICAL,
            field_path=field_path,
            producer={"allowed_values": producer.allowed_values},
            consumer={"allowed_values": consumer.allowed_values},
            message=(
                f"Field '{field_path}' Producer can emit {sorted(unexpected, key=str)!r}"
                " but Consumer does not accept those values."
            ),
            producer_fix=(
                f"Restrict the allowed values for field '{field_path}'"
                f" to {consumer.allowed_values}."
            ),
            consumer_fix=(
                f"Expand the allowed values for field '{field_path}'"
                f" to include {producer.allowed_values}."
            ),
        )
