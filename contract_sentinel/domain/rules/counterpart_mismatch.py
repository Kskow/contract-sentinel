from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractSchema


def check_counterpart_mismatch(
    producers: list[ContractSchema],
    consumers: list[ContractSchema],
) -> Violation | None:
    """Warns when a topic has producers but no consumers, or the other way round."""
    if consumers and not producers:
        message = (
            f"Topic '{consumers[0].topic}' has "
            f"{len(consumers)} consumer(s) but no matching producer."
        )
    elif producers and not consumers:
        message = (
            f"Topic '{producers[0].topic}' has "
            f"{len(producers)} producer(s) but no matching consumer."
        )
    else:
        return None

    return Violation(
        rule=RuleName.COUNTERPART_MISMATCH,
        severity=Severity.WARNING,
        field_path="",
        producer={},
        consumer={},
        message=message,
    )
