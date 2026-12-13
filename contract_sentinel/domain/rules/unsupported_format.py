from __future__ import annotations

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation


def unsupported_format_violation(reason: str) -> Violation:
    """Warns that a stored contract was skipped because its format version cannot be read.

    A warning, not a failure: one repository that has not republished yet must not block
    everyone else's CI.
    """
    return Violation(
        rule=RuleName.UNSUPPORTED_FORMAT,
        severity=Severity.WARNING,
        field_path="",
        producer={},
        consumer={},
        message=reason,
    )
