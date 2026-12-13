from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import FieldType

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.schema import (
    ContractField,
    ContractSchema,
    UnknownFieldBehaviour,
)


def create_violation(
    rule: RuleName,
    severity: Severity = Severity.CRITICAL,
    field_path: str = "field_name",
    producer: dict | None = None,
    consumer: dict | None = None,
    message: str = "",
    producer_fix: str = "",
    consumer_fix: str = "",
) -> Violation:
    return Violation(
        rule=rule,
        severity=severity,
        field_path=field_path,
        producer=producer or {},
        consumer=consumer or {},
        message=message,
        producer_fix=producer_fix,
        consumer_fix=consumer_fix,
    )


def create_field(
    type: FieldType = FieldType.STRING,
    *,
    is_required: bool = True,
    is_nullable: bool = False,
    allowed_values: list | None = None,
    fields: dict[str, ContractField] | None = None,
    unknown: UnknownFieldBehaviour | None = None,
    items: ContractField | None = None,
    values: ContractField | None = None,
) -> ContractField:
    return ContractField(
        type=type,
        is_required=is_required,
        is_nullable=is_nullable,
        allowed_values=allowed_values,
        fields=fields,
        unknown=unknown,
        items=items,
        values=values,
    )


def create_element(
    type: FieldType = FieldType.STRING,
    *,
    is_nullable: bool = False,
    allowed_values: list | None = None,
    fields: dict[str, ContractField] | None = None,
    unknown: UnknownFieldBehaviour | None = None,
    items: ContractField | None = None,
    values: ContractField | None = None,
) -> ContractField:
    """An array item or map value: like a property, but never required."""
    return create_field(
        type,
        is_required=False,
        is_nullable=is_nullable,
        allowed_values=allowed_values,
        fields=fields,
        unknown=unknown,
        items=items,
        values=values,
    )


def create_schema(
    fields: dict[str, ContractField] | None = None,
    *,
    topic: str = "orders",
    role: Role = Role.PRODUCER,
    repository: str = "test-repo",
    class_name: str = "OrderSchema",
    unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.FORBID,
) -> ContractSchema:
    return ContractSchema(
        topic=topic,
        role=role,
        repository=repository,
        class_name=class_name,
        payload=ContractField(FieldType.OBJECT, fields=fields or {}, unknown=unknown),
    )
