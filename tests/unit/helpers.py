from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.violation import Violation

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.schema import (
    ARRAY_ITEM_NAME,
    ContractField,
    ContractSchema,
    UnknownFieldBehaviour,
)


def create_violation(
    rule: RuleName,
    severity: str = "CRITICAL",
    field_path: str = "field_name",
    producer: dict | None = None,
    consumer: dict | None = None,
    message: str = "",
) -> Violation:
    return Violation(
        rule=rule,
        severity=severity,
        field_path=field_path,
        producer=producer or {},
        consumer=consumer or {},
        message=message,
    )


def create_field(
    name: str = "field",
    type: str = "string",
    *,
    is_required: bool = True,
    is_nullable: bool = False,
    allowed_values: list | None = None,
    fields: list[ContractField] | None = None,
    unknown: UnknownFieldBehaviour | None = None,
    items: ContractField | None = None,
    values: ContractField | None = None,
) -> ContractField:
    return ContractField(
        name=name,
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
    type: str = "string",
    *,
    name: str = ARRAY_ITEM_NAME,
    is_nullable: bool = False,
    allowed_values: list | None = None,
    fields: list[ContractField] | None = None,
    unknown: UnknownFieldBehaviour | None = None,
    items: ContractField | None = None,
    values: ContractField | None = None,
) -> ContractField:
    return create_field(
        name,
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
    fields: list[ContractField] | None = None,
    *,
    topic: str = "orders",
    role: str = "producer",
    repository: str = "test-repo",
    class_name: str = "OrderSchema",
    unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.FORBID,
) -> ContractSchema:
    return ContractSchema(
        topic=topic,
        role=role,
        repository=repository,
        class_name=class_name,
        unknown=unknown,
        fields=fields or [],
    )
