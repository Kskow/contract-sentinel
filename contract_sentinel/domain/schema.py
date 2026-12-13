from __future__ import annotations

import dataclasses
from enum import StrEnum
from typing import Any

from contract_sentinel.domain.errors import UnsupportedContractFormatError
from contract_sentinel.domain.participant import Role

# Bump whenever the stored JSON shape changes; contracts with another version are rejected.
CONTRACT_FORMAT_VERSION = 2


class FieldType(StrEnum):
    """JSON type of a value on the wire."""

    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"


class UnknownFieldBehaviour(StrEnum):
    """How a schema handles fields not declared in its definition.

    FORBID — unknown fields raise a validation error (default).
    IGNORE — unknown fields are silently dropped.
    ALLOW  — unknown fields are passed through as-is.
    """

    FORBID = "forbid"
    IGNORE = "ignore"
    ALLOW = "allow"


@dataclasses.dataclass
class ContractField:
    """Canonical representation of a value in a contract: a property, array item or map value.

    Only fields that cross the wire for the schema's role are listed — the parser drops
    fields a producer never sends or a consumer never reads.

        type            — JSON type of the value.
        is_required     — property must be present in the payload (always False for elements).
        is_nullable     — value may be null.
        allowed_values  — closed set of accepted values (OneOf / Enum).
        fields, unknown — properties of a fixed-schema object, keyed by wire name, and its
                          unknown-field policy.
        items           — element of an array.
        values          — value of a map (JSON keys are always strings).

    An object with neither ``fields`` nor ``values`` is an open map that accepts anything.
    Flags are omitted from the serialised JSON when False, everything else when None.
    """

    type: FieldType
    is_required: bool = False
    is_nullable: bool = False
    allowed_values: list[Any] | None = None
    fields: dict[str, ContractField] | None = None
    unknown: UnknownFieldBehaviour | None = None
    items: ContractField | None = None
    values: ContractField | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"type": self.type.value}
        if self.is_required:
            result["is_required"] = True
        if self.is_nullable:
            result["is_nullable"] = True
        if self.allowed_values is not None:
            result["allowed_values"] = self.allowed_values
        if self.fields is not None:
            result["fields"] = {name: field.to_dict() for name, field in self.fields.items()}
        if self.unknown is not None:
            result["unknown"] = self.unknown.value
        if self.items is not None:
            result["items"] = self.items.to_dict()
        if self.values is not None:
            result["values"] = self.values.to_dict()
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractField:
        fields: dict[str, ContractField] | None = None
        if (raw_fields := data.get("fields")) is not None:
            fields = {name: cls.from_dict(raw_field) for name, raw_field in raw_fields.items()}
        unknown = data.get("unknown")
        items = data.get("items")
        values = data.get("values")
        return cls(
            type=FieldType(data["type"]),
            is_required=data.get("is_required", False),
            is_nullable=data.get("is_nullable", False),
            allowed_values=data.get("allowed_values"),
            fields=fields,
            unknown=UnknownFieldBehaviour(unknown) if unknown is not None else None,
            items=cls.from_dict(items) if items is not None else None,
            values=cls.from_dict(values) if values is not None else None,
        )


@dataclasses.dataclass
class ContractSchema:
    """Canonical envelope for a contract published by one participant.

    Produced by the parser adapter from a decorated schema class and stored in
    Storage as JSON. Consumed by the validator to compare producer/consumer pairs.
    ``payload`` is the message itself: an object node like any nested object.
    """

    topic: str
    role: Role
    repository: str
    class_name: str
    payload: ContractField

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_version": CONTRACT_FORMAT_VERSION,
            "topic": self.topic,
            "role": self.role.value,
            "repository": self.repository,
            "class_name": self.class_name,
            "payload": self.payload.to_dict(),
        }

    def to_store_key(self) -> str:
        """Return the canonical relative S3 key for this contract."""
        return f"{self.topic}/{self.role.value}/{self.repository}/{self.class_name}.json"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractSchema:
        if (format_version := data.get("format_version")) != CONTRACT_FORMAT_VERSION:
            raise UnsupportedContractFormatError(
                f"Contract {data['topic']}/{data['role']}/{data['repository']}/"
                f"{data['class_name']} uses format version {format_version}, but this version"
                f" of contract-sentinel reads version {CONTRACT_FORMAT_VERSION}."
                " Republish it with `sentinel publish-contracts`."
            )
        return cls(
            topic=data["topic"],
            role=Role(data["role"]),
            repository=data["repository"],
            class_name=data["class_name"],
            payload=ContractField.from_dict(data["payload"]),
        )
