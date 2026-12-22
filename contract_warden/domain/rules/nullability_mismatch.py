from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField


def check_nullability_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the producer allows null but the consumer does not."""
    if not producer.is_nullable or consumer.is_nullable:
        return None
    message = f"Field '{field_path}' allows null in Producer but Consumer expects a value."
    return Violation(RuleName.NULLABILITY_MISMATCH, Severity.CRITICAL, field_path, message)
