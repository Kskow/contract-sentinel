from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import FieldType

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField

# (producer type, consumer type) pairs that differ but are safe on the wire: every JSON integer
# is a valid number. The reverse is not — an integer consumer rejects or truncates 1.5.
_COMPATIBLE_TYPES = {(FieldType.INTEGER, FieldType.NUMBER)}


def check_type_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the consumer cannot read the type the producer sends.

    A side whose type is ANY (unmapped by its parser) is never a type mismatch.
    """
    if FieldType.ANY in (producer.type, consumer.type):
        return None
    if producer.type == consumer.type or (producer.type, consumer.type) in _COMPATIBLE_TYPES:
        return None

    return Violation(
        rule=RuleName.TYPE_MISMATCH,
        severity=Severity.CRITICAL,
        field_path=field_path,
        producer={"type": producer.type},
        consumer={"type": consumer.type},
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
