from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractSchema


class CounterpartMismatchRule:
    """Rule that checks if a topic group has both producers and consumers."""

    def check(
        self,
        producers: list[ContractSchema],
        consumers: list[ContractSchema],
    ) -> list[Violation]:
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
            return []

        return [
            Violation(
                rule=RuleName.COUNTERPART_MISMATCH,
                severity="WARNING",
                field_path="",
                producer={},
                consumer={},
                message=message,
            )
        ]
