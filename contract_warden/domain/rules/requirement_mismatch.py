from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField


def check_requirement_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when a field is optional in the producer but required in the consumer."""
    if producer.is_required or not consumer.is_required:
        return None
    message = f"Field '{field_path}' is optional in Producer but required in Consumer."
    return Violation(RuleName.REQUIREMENT_MISMATCH, Severity.CRITICAL, field_path, message)
