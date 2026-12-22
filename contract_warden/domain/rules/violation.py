from dataclasses import dataclass
from enum import StrEnum

from contract_warden.domain.rules.rule import RuleName


class Severity(StrEnum):
    """CRITICAL violations fail validation; WARNING violations are only reported."""

    CRITICAL = "CRITICAL"
    WARNING = "WARNING"


@dataclass
class Violation:
    """One broken expectation between a producer and a consumer."""

    rule: RuleName
    severity: Severity
    field_path: str
    message: str
