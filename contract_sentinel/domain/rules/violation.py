from dataclasses import dataclass
from enum import StrEnum

from contract_sentinel.domain.rules.rule import RuleName


class Severity(StrEnum):
    """CRITICAL violations fail validation; WARNING violations are only reported."""

    CRITICAL = "CRITICAL"
    WARNING = "WARNING"


@dataclass
class Violation:
    """One broken expectation between a producer and a consumer. Warnings carry no fixes."""

    rule: RuleName
    severity: Severity
    field_path: str
    message: str
    producer_fix: str = ""
    consumer_fix: str = ""
