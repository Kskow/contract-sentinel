from __future__ import annotations

from typing import TYPE_CHECKING, Any

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.rule import Rule, RuleName
from contract_sentinel.domain.rules.violation import Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField

# Metadata keys that must be equal on both sides. Any other key — e.g. one left over in a
# contract published by an older version — is ignored.
_EXACT_MATCH_KEYS = ("item_type", "key_type", "value_type")


class MetadataMismatchRule(Rule):
    """Single entry-point for producer/consumer metadata validation.

    Consumer-driven throughout: keys present on the producer but absent on the
    consumer are ignored — the consumer defines the contract.
    """

    def check(self, producer: ContractField, consumer: ContractField) -> list[Violation]:
        if consumer.metadata is None:
            return []

        producer_metadata = producer.metadata or {}
        violations: list[Violation] = []

        if "allowed_values" in consumer.metadata:
            violations.extend(
                self._compare_allowed_values(
                    producer.name,
                    producer_metadata.get("allowed_values"),
                    consumer.metadata["allowed_values"],
                )
            )

        for key in _EXACT_MATCH_KEYS:
            if key in consumer.metadata and producer_metadata.get(key) != consumer.metadata[key]:
                violations.append(
                    self._key_mismatch(
                        producer.name, key, producer_metadata.get(key), consumer.metadata[key]
                    )
                )

        return violations

    def _compare_allowed_values(
        self,
        field_path: str,
        producer_values: list[Any] | None,
        consumer_values: list[Any],
    ) -> list[Violation]:
        """Fails when the producer can emit a value the consumer does not accept."""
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

    def _key_mismatch(
        self, field_path: str, key: str, producer_value: object, consumer_value: object
    ) -> Violation:
        return Violation(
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
