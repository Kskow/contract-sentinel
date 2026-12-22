from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField


def check_allowed_values_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the producer can send a value the consumer does not accept."""
    accepted = consumer.allowed_values
    if accepted is None:
        return None

    if producer.allowed_values is None:
        message = (
            f"Field '{field_path}' Producer has no allowed-values constraint but Consumer restricts"
            " accepted values — Producer may emit values Consumer will reject."
        )
    else:
        unexpected = [value for value in producer.allowed_values if value not in accepted]
        if not unexpected:
            return None
        message = (
            f"Field '{field_path}' Producer can emit {sorted(unexpected, key=str)!r}"
            " but Consumer does not accept those values."
        )
    return Violation(RuleName.ALLOWED_VALUES_MISMATCH, Severity.CRITICAL, field_path, message)
