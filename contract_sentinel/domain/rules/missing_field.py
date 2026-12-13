from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


class MissingFieldRule:
    """Fails when the consumer requires a field the producer does not declare at all.

    Intentionally does **not** extend ``Rule`` — it only ever sees the consumer side, so the
    engine calls it directly for consumer-only fields.
    """

    def check(self, field_path: str, consumer: ContractField) -> Violation | None:
        if not consumer.is_required:
            return None

        return Violation(
            rule=RuleName.MISSING_FIELD,
            severity=Severity.CRITICAL,
            field_path=field_path,
            producer={"exists": False},
            consumer={"is_required": consumer.is_required},
            message=f"Field '{field_path}' is missing in Producer but required in Consumer.",
            producer_fix=f"Add '{field_path}' as a required field.",
            consumer_fix=(
                f"Add a 'load_default' to field '{field_path}', or mark it as not required."
            ),
        )
