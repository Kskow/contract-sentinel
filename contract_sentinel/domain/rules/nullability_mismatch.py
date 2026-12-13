from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


def check_nullability_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the producer allows null but the consumer does not."""
    if not producer.is_nullable or consumer.is_nullable:
        return None

    return Violation(
        rule=RuleName.NULLABILITY_MISMATCH,
        severity=Severity.CRITICAL,
        field_path=field_path,
        producer={"is_nullable": producer.is_nullable},
        consumer={"is_nullable": consumer.is_nullable},
        message=f"Field '{field_path}' allows null in Producer but Consumer expects a value.",
        producer_fix=f"Remove the nullable constraint from field '{field_path}'.",
        consumer_fix=f"Mark field '{field_path}' as nullable.",
    )
