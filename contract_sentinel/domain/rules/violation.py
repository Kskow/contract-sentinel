from __future__ import annotations

import dataclasses
from enum import StrEnum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.rule import RuleName


class Severity(StrEnum):
    """CRITICAL violations fail validation; WARNING violations are reported only."""

    CRITICAL = "CRITICAL"
    WARNING = "WARNING"


@dataclasses.dataclass
class Violation:
    """One broken expectation between a producer and a consumer.

    ``producer_fix`` / ``consumer_fix`` are copy-paste instructions for each side; they are
    empty for WARNING violations, which need no fix.
    """

    rule: RuleName
    severity: Severity
    field_path: str
    producer: dict[str, Any]
    consumer: dict[str, Any]
    message: str
    producer_fix: str = ""
    consumer_fix: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "field_path": self.field_path,
            "producer": self.producer,
            "consumer": self.consumer,
            "message": self.message,
        }
