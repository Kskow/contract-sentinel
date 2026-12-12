from __future__ import annotations

from typing import TYPE_CHECKING, Any

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.rule import Rule, RuleName
from contract_sentinel.domain.rules.violation import Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


class MetadataMismatchRule(Rule):
    """Single entry-point for producer/consumer metadata validation.

    Consumer-driven throughout: keys present on the producer but absent on the
    consumer are ignored — the consumer defines the contract.
    """

    def check(
        self, producer: ContractField | None, consumer: ContractField | None
    ) -> list[Violation]:
        if producer is None or consumer is None:
            return []
        if consumer.metadata is None:
            return []

        violations: list[Violation] = []

        for key in consumer.metadata:
            match key:
                case "allowed_values":
                    violations.extend(self._compare_allowed_values(producer, consumer))
                case _:
                    violations.extend(self._check_key_mismatch(producer, consumer, key))

        return violations

    def _compare_allowed_values(
        self, producer: ContractField, consumer: ContractField
    ) -> list[Violation]:
        """Fails when the producer can emit a value the consumer does not accept."""
        consumer_values: list[Any] = consumer.metadata.get("allowed_values")  # type: ignore[union-attr]
        producer_values: list[Any] | None = (producer.metadata or {}).get("allowed_values")
        field_path = producer.name

        if producer_values is None:
            return [
                Violation(
                    rule=RuleName.METADATA_ALLOWED_VALUES_MISMATCH,
                    severity="CRITICAL",
                    field_path=field_path,
                    producer={"allowed_values": None},
                    consumer={"allowed_values": consumer_values},
                    message=(
                        f"Field '{field_path}' Producer has no allowed-values constraint"
                        " but Consumer restricts accepted values"
                        " — Producer may emit values Consumer will reject."
                    ),
                )
            ]

        unexpected = set(producer_values) - set(consumer_values)
        if not unexpected:
            return []

        return [
            Violation(
                rule=RuleName.METADATA_ALLOWED_VALUES_MISMATCH,
                severity="CRITICAL",
                field_path=field_path,
                producer={"allowed_values": producer_values},
                consumer={"allowed_values": consumer_values},
                message=(
                    f"Field '{field_path}' Producer can emit {sorted(unexpected, key=str)!r}"
                    " but Consumer does not accept those values."
                ),
            )
        ]

    def suggest_fix(self, violation: Violation) -> FixSuggestion | None:
        path = violation.field_path
        producer = violation.producer
        consumer = violation.consumer
        match violation.rule:
            case RuleName.METADATA_ALLOWED_VALUES_MISMATCH:
                if producer.get("allowed_values") is None:
                    producer_instruction = (
                        f"Add an allowed-values constraint to field '{path}'"
                        f" whose values are a subset of {consumer['allowed_values']}."
                    )
                else:
                    producer_instruction = (
                        f"Restrict the allowed values for field '{path}'"
                        f" to {consumer['allowed_values']}."
                    )
                return FixSuggestion(
                    producer_suggestion=producer_instruction,
                    consumer_suggestion=(
                        f"Expand the allowed values for field '{path}'"
                        f" to include {producer['allowed_values']}."
                    ),
                )
            case RuleName.METADATA_KEY_MISMATCH:
                # Each dict carries exactly one key — the metadata attribute name.
                key = next(iter(consumer))
                return FixSuggestion(
                    producer_suggestion=(
                        f"Change metadata '{key}' on field '{path}' to '{consumer[key]}'."
                    ),
                    consumer_suggestion=(
                        f"Change metadata '{key}' on field '{path}' to '{producer[key]}'."
                    ),
                )
            case _:
                return None

    def _check_key_mismatch(
        self,
        producer: ContractField,
        consumer: ContractField,
        key: str,
    ) -> list[Violation]:
        consumer_value: Any = consumer.metadata.get(key)  # type: ignore[union-attr]
        producer_value: Any = producer.metadata.get(key) if producer.metadata is not None else None

        if producer_value == consumer_value:
            return []

        field_path = producer.name

        return [
            Violation(
                rule=RuleName.METADATA_KEY_MISMATCH,
                severity="CRITICAL",
                field_path=field_path,
                producer={key: producer_value},
                consumer={key: consumer_value},
                message=(
                    f"Field '{field_path}' has mismatched metadata '{key}':"
                    f" Producer has '{producer_value}',"
                    f" Consumer expects '{consumer_value}'."
                ),
            )
        ]
