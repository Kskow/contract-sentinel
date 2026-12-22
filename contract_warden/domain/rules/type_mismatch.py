from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.violation import Severity, Violation
from contract_warden.domain.schema import ContractField, FieldType


def check_type_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the consumer cannot read the type the producer sends."""
    if producer.type == consumer.type or FieldType.ANY in (producer.type, consumer.type):
        return None
    # A number sent as a string, like "12.50", is still read as a number.
    value_type = producer.numeric_type or producer.type
    if value_type == consumer.type:
        return None
    # Every JSON integer is a valid number. The reverse is not true.
    if value_type is FieldType.INTEGER and consumer.type is FieldType.NUMBER:
        return None

    return Violation(
        rule=RuleName.TYPE_MISMATCH,
        severity=Severity.CRITICAL,
        field_path=field_path,
        message=(
            f"Field '{field_path}' is a '{producer.type}' in Producer"
            f" but Consumer expects a '{consumer.type}'."
        ),
        producer_fix=(
            f"Change the type of field '{field_path}' from '{producer.type}' to '{consumer.type}'."
        ),
        consumer_fix=(
            f"Change the type of field '{field_path}' from '{consumer.type}' to '{producer.type}'."
        ),
    )
