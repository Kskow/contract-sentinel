from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation


def unsupported_format_violation(reason: str) -> Violation:
    """Warns that a stored contract was skipped, so one repository cannot block everyone's CI."""
    return Violation(
        rule=RuleName.UNSUPPORTED_FORMAT,
        severity=Severity.WARNING,
        field_path="",
        message=reason,
    )
