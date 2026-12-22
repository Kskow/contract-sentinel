from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField


def check_missing_field(field_path: str, consumer: ContractField) -> Violation | None:
    """Fails when the consumer requires a field the producer does not declare at all."""
    if not consumer.is_required:
        return None
    message = f"Field '{field_path}' is missing in Producer but required in Consumer."
    return Violation(RuleName.MISSING_FIELD, Severity.CRITICAL, field_path, message)
