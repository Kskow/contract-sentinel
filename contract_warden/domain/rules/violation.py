from dataclasses import dataclass
from enum import StrEnum


class RuleName(StrEnum):
    TYPE_MISMATCH = "TYPE_MISMATCH"
    MISSING_FIELD = "MISSING_FIELD"
    REQUIREMENT_MISMATCH = "REQUIREMENT_MISMATCH"
    NULLABILITY_MISMATCH = "NULLABILITY_MISMATCH"
    STRUCTURE_MISMATCH = "STRUCTURE_MISMATCH"
    UNDECLARED_FIELD = "UNDECLARED_FIELD"
    COUNTERPART_MISMATCH = "COUNTERPART_MISMATCH"
    ALLOWED_VALUES_MISMATCH = "ALLOWED_VALUES_MISMATCH"
    FORMAT_MISMATCH = "FORMAT_MISMATCH"
    TIMEZONE_MISMATCH = "TIMEZONE_MISMATCH"
    UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"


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
