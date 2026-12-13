from __future__ import annotations

import json
from typing import TYPE_CHECKING

from contract_sentinel.adapters.contract_store import ContractStore
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import (
    ContractField,
    ContractSchema,
    FieldType,
    UnknownFieldBehaviour,
)

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.rule import RuleName


class InMemoryStore(ContractStore):
    """A ContractStore over a dict. A key in ``errors`` makes writing or deleting it raise."""

    def __init__(self, *schemas: ContractSchema) -> None:
        self.files = {schema.to_store_key(): json.dumps(schema.to_dict()) for schema in schemas}
        self.errors: dict[str, Exception] = {}

    def get_file(self, key: str) -> str | None:
        return self.files.get(key)

    def put_file(self, key: str, content: str) -> None:
        if key in self.errors:
            raise self.errors[key]
        self.files[key] = content

    def list_files(self, prefix: str) -> list[str]:
        return [key for key in self.files if key.startswith(prefix)]

    def delete_file(self, key: str) -> None:
        if key in self.errors:
            raise self.errors[key]
        self.files.pop(key, None)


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
