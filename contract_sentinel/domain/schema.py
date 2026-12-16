from __future__ import annotations

import dataclasses
from enum import StrEnum
from typing import Any

from contract_sentinel.domain.errors import UnsupportedContractFormatError
from contract_sentinel.domain.participant import Role

# Bump whenever the stored JSON shape changes. Only this version is read: a contract in any other
# format is skipped with a warning until its repository republishes it.
CONTRACT_FORMAT_VERSION = 1


class FieldType(StrEnum):
    """JSON type of a value on the wire.

    ANY marks a field whose type the parser cannot map (e.g. a custom field): it is still
    checked for presence, requirement and nullability, but never for type.
    """

    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"
    ANY = "any"


class UnknownFieldBehaviour(StrEnum):
    """How a schema handles fields not declared in its definition.

    FORBID — unknown fields raise a validation error (default).
    IGNORE — unknown fields are silently dropped.
    ALLOW  — unknown fields are passed through as-is.
    """

    FORBID = "forbid"
    IGNORE = "ignore"
    ALLOW = "allow"


class TemporalKind(StrEnum):
    """Which temporal value a field carries."""

    DATETIME = "datetime"
    DATE = "date"
    TIME = "time"


class Timezone(StrEnum):
    """Timezone awareness of a datetime."""

    NAIVE = "naive"
    AWARE = "aware"


@dataclasses.dataclass(frozen=True)
class TemporalFormat:
    """Wire format of a datetime, date or time.

    format   — "iso", "rfc", "timestamp", "timestamp_ms" or a strftime pattern.
    timezone — datetimes only: what a producer sends, or all a consumer accepts. None: either.
    """

    kind: TemporalKind
    format: str
    timezone: Timezone | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"kind": self.kind.value, "format": self.format}
        if self.timezone is not None:
            result["timezone"] = self.timezone.value
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemporalFormat:
        timezone = data.get("timezone")
        return cls(
            kind=TemporalKind(data["kind"]),
            format=data["format"],
            timezone=Timezone(timezone) if timezone is not None else None,
        )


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
        temporal        — wire format of a datetime, date or time.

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
    temporal: TemporalFormat | None = None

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
        if self.temporal is not None:
            result["temporal"] = self.temporal.to_dict()
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractField:
        fields: dict[str, ContractField] | None = None
        if (raw_fields := data.get("fields")) is not None:
            fields = {name: cls.from_dict(raw_field) for name, raw_field in raw_fields.items()}
        unknown = data.get("unknown")
        items = data.get("items")
        values = data.get("values")
        temporal = data.get("temporal")
        return cls(
            type=FieldType(data["type"]),
            is_required=data.get("is_required", False),
            is_nullable=data.get("is_nullable", False),
            allowed_values=data.get("allowed_values"),
            fields=fields,
            unknown=UnknownFieldBehaviour(unknown) if unknown is not None else None,
            items=cls.from_dict(items) if items is not None else None,
            values=cls.from_dict(values) if values is not None else None,
            temporal=TemporalFormat.from_dict(temporal) if temporal is not None else None,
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
        """Return the canonical relative store key for this contract."""
        return str(ContractKey(self.topic, self.role, self.repository, self.class_name))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractSchema:
        if (format_version := data.get("format_version")) != CONTRACT_FORMAT_VERSION:
            raise UnsupportedContractFormatError(
                f"Contract {data['topic']}/{data['role']}/{data['repository']}/"
                f"{data['class_name']} uses format version {format_version}, but this version"
                f" of contract-sentinel reads only version {CONTRACT_FORMAT_VERSION}."
                " Republish it with `sentinel publish-contracts`."
            )
        return cls(
            topic=data["topic"],
            role=Role(data["role"]),
            repository=data["repository"],
            class_name=data["class_name"],
            payload=ContractField.from_dict(data["payload"]),
        )


@dataclasses.dataclass(frozen=True)
class ContractKey:
    """Where a contract lives in the store: ``<topic>/<role>/<repository>/<class_name>.json``.

    The topic may itself contain slashes; the other parts may not.
    """

    topic: str
    role: Role
    repository: str
    class_name: str

    def __str__(self) -> str:
        return f"{self.topic}/{self.role}/{self.repository}/{self.class_name}.json"

    @classmethod
    def parse(cls, key: str) -> ContractKey | None:
        """Return the key's parts, or None when *key* is not a contract key."""
        parts = key.rsplit("/", 3)
        if len(parts) != 4 or not parts[3].endswith(".json") or not all(parts):
            return None
        topic, role, repository, file_name = parts
        if role not in {member.value for member in Role}:
            return None
        class_name = file_name.removesuffix(".json")
        return cls(topic, Role(role), repository, class_name) if class_name else None
