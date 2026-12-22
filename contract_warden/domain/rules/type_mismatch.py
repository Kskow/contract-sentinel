from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField, FieldType


def check_type_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the consumer cannot read the type the producer sends.

    A string that holds a number, like "12.50", can be read as either; an integer is also a number.
    """
    readable_types = [producer.type, producer.numeric_type]
    if FieldType.INTEGER in readable_types:
        readable_types.append(FieldType.NUMBER)
    if consumer.type in readable_types or FieldType.ANY in (producer.type, consumer.type):
        return None
    message = (
        f"Field '{field_path}' is a '{producer.type}' in Producer"
        f" but Consumer expects a '{consumer.type}'."
    )
    return Violation(RuleName.TYPE_MISMATCH, Severity.CRITICAL, field_path, message)
