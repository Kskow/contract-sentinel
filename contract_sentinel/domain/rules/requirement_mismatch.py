from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import Rule, RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField


class RequirementMismatchRule(Rule):
    """Fails when a field is optional in the producer but required in the consumer."""

    def check(
        self, field_path: str, producer: ContractField, consumer: ContractField
    ) -> Violation | None:
        if producer.is_required or not consumer.is_required:
            return None

        return Violation(
            rule=RuleName.REQUIREMENT_MISMATCH,
            severity=Severity.CRITICAL,
            field_path=field_path,
            producer={"is_required": producer.is_required},
            consumer={"is_required": consumer.is_required},
            message=f"Field '{field_path}' is optional in Producer but required in Consumer.",
            producer_fix=f"Mark field '{field_path}' as required.",
            consumer_fix=(
                f"Add a 'load_default' to field '{field_path}', or mark it as not required."
            ),
        )
