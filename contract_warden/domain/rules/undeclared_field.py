from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import UnknownFieldBehaviour


def check_undeclared_field(
    field_path: str, unknown: UnknownFieldBehaviour | None
) -> Violation | None:
    """Fails when the producer sends a field the consumer does not declare and forbids."""
    if unknown is not UnknownFieldBehaviour.FORBID:
        return None
    message = (
        f"Field '{field_path}' is sent by Producer but is not declared in Consumer"
        " (unknown=forbid)."
    )
    return Violation(RuleName.UNDECLARED_FIELD, Severity.CRITICAL, field_path, message)
