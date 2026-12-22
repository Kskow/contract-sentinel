from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractField, FieldType

# From least to most constrained.
_OBJECT_SHAPES = ["an open map", "a typed map", "a fixed-schema object"]


def check_structure_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the producer's object is less constrained than the consumer's.

    An open map (``Dict()``) can send anything, a typed map (``Dict(values=…)``) only checks
    values, and a fixed-schema object (``Nested``) checks every property.
    """
    if producer.type is not FieldType.OBJECT or consumer.type is not FieldType.OBJECT:
        return None
    producer_shape = _object_shape(producer)
    consumer_shape = _object_shape(consumer)
    if _OBJECT_SHAPES.index(producer_shape) >= _OBJECT_SHAPES.index(consumer_shape):
        return None

    return Violation(
        rule=RuleName.STRUCTURE_MISMATCH,
        severity=Severity.CRITICAL,
        field_path=field_path,
        message=(
            f"Field '{field_path}' is {producer_shape} in Producer"
            f" but Consumer expects {consumer_shape}."
        ),
        producer_fix=f"Change field '{field_path}' to {consumer_shape}.",
        consumer_fix=f"Change field '{field_path}' to {producer_shape}.",
    )


def _object_shape(field: ContractField) -> str:
    if field.fields is not None:
        return "a fixed-schema object"
    if field.values is not None:
        return "a typed map"
    return "an open map"
