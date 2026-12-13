from __future__ import annotations

import dataclasses
from enum import StrEnum
from typing import Any


class UnknownFieldBehaviour(StrEnum):
    """How a schema handles fields not declared in its definition.

    FORBID — unknown fields raise a validation error (default).
    IGNORE — unknown fields are silently dropped.
    ALLOW  — unknown fields are passed through as-is.
    """

    FORBID = "forbid"
    IGNORE = "ignore"
    ALLOW = "allow"


# Names given to the element of an array and the value of a map. Violation paths join them
# to the parent without a dot, e.g. "tags[]" or "scores{}.count".
ARRAY_ITEM_NAME = "[]"
MAP_VALUE_NAME = "{}"


@dataclasses.dataclass
class ContractField:
    """Canonical representation of a single field in a contract schema.

    Only fields that cross the wire for the schema's role are listed — the parser drops
    fields a producer never sends or a consumer never reads.

        name            — wire name (data_key if set), or ARRAY_ITEM_NAME / MAP_VALUE_NAME
                          for an element.
        type            — JSON type: string, integer, number, boolean, array or object.
        is_required     — field must be present in the payload (always False for elements).
        is_nullable     — field may be null.
        allowed_values  — closed set of accepted values (OneOf / Enum).
        fields, unknown — properties of a fixed-schema object and its unknown-field policy.
        items           — element of an array.
        values          — value of a map (JSON keys are always strings).

    An object with neither ``fields`` nor ``values`` is an open map that accepts anything.
    """

    name: str
    type: str
    is_required: bool
    is_nullable: bool
    allowed_values: list[Any] | None = None
    fields: list[ContractField] | None = None
    unknown: UnknownFieldBehaviour | None = None
    items: ContractField | None = None
    values: ContractField | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "name": self.name,
            "type": self.type,
            "is_required": self.is_required,
            "is_nullable": self.is_nullable,
        }
        if self.allowed_values is not None:
            result["allowed_values"] = self.allowed_values
        if self.fields is not None:
            result["fields"] = [field.to_dict() for field in self.fields]
        if self.unknown is not None:
            result["unknown"] = self.unknown.value
        if self.items is not None:
            result["items"] = self.items.to_dict()
        if self.values is not None:
            result["values"] = self.values.to_dict()
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractField:
        fields = data.get("fields")
        unknown = data.get("unknown")
        items = data.get("items")
        values = data.get("values")
        return cls(
            name=data["name"],
            type=data["type"],
            is_required=data["is_required"],
            is_nullable=data["is_nullable"],
            allowed_values=data.get("allowed_values"),
            fields=[cls.from_dict(field) for field in fields] if fields is not None else None,
            unknown=UnknownFieldBehaviour(unknown) if unknown is not None else None,
            items=cls.from_dict(items) if items is not None else None,
            values=cls.from_dict(values) if values is not None else None,
        )


@dataclasses.dataclass
class ContractSchema:
    """Canonical envelope for a contract published by one participant.

    Produced by the parser adapter from a decorated schema class and stored in
    Storage as JSON. Consumed by the validator to compare producer/consumer pairs.
    """

    topic: str
    role: str
    repository: str
    class_name: str
    unknown: UnknownFieldBehaviour
    fields: list[ContractField]

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "role": self.role,
            "repository": self.repository,
            "class_name": self.class_name,
            "unknown": self.unknown.value,
            "fields": [f.to_dict() for f in self.fields],
        }

    def to_store_key(self) -> str:
        """Return the canonical relative S3 key for this contract."""
        return f"{self.topic}/{self.role}/{self.repository}/{self.class_name}.json"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractSchema:
        return cls(
            topic=data["topic"],
            role=data["role"],
            repository=data["repository"],
            class_name=data["class_name"],
            unknown=UnknownFieldBehaviour(data["unknown"]),
            fields=[ContractField.from_dict(f) for f in data["fields"]],
        )
