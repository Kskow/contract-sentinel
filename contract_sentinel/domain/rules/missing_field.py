from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.report import FixSuggestion
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


class MissingFieldRule:
    """Fails when the consumer requires a field the producer does not declare at all.

    Intentionally does **not** extend ``Rule`` — it only ever sees the consumer side, so the
    engine calls it directly for consumer-only fields.
    """

    def check(self, consumer: ContractField) -> list[Violation]:
        if not consumer.is_required:
            return []

        field_path = consumer.name
        return [
            Violation(
                rule=RuleName.MISSING_FIELD,
                severity="CRITICAL",
                field_path=field_path,
                producer={"exists": False},
                consumer={"is_required": consumer.is_required},
                message=f"Field '{field_path}' is missing in Producer but required in Consumer.",
            )
        ]

    def suggest_fix(self, violation: Violation) -> FixSuggestion | None:
        path = violation.field_path
        return FixSuggestion(
            producer_suggestion=f"Add '{path}' as a required field.",
            consumer_suggestion=(
                f"Add a 'load_default' to field '{path}', or mark it as not required."
            ),
        )
