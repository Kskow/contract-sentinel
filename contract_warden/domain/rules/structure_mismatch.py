from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField, FieldType

# From least to most constrained: Dict(), Dict(values=…) and Nested.
_OBJECT_SHAPES = ["an open map", "a typed map", "a fixed-schema object"]


def check_structure_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the producer's object is less constrained than the consumer's."""
    if producer.type is not FieldType.OBJECT or consumer.type is not FieldType.OBJECT:
        return None
    producer_shape = _object_shape(producer)
    consumer_shape = _object_shape(consumer)
    if _OBJECT_SHAPES.index(producer_shape) >= _OBJECT_SHAPES.index(consumer_shape):
        return None
    message = (
        f"Field '{field_path}' is {producer_shape} in Producer"
        f" but Consumer expects {consumer_shape}."
    )
    return Violation(RuleName.STRUCTURE_MISMATCH, Severity.CRITICAL, field_path, message)


def _object_shape(field: ContractField) -> str:
    if field.fields is not None:
        return "a fixed-schema object"
    return "an open map" if field.values is None else "a typed map"
