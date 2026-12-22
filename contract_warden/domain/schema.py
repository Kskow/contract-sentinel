from __future__ import annotations

import dataclasses
from enum import StrEnum
from typing import Any

from contract_warden.domain.errors import UnsupportedContractFormatError
from contract_warden.domain.participant import Role

# Bump whenever the stored JSON changes shape: contracts in any other version are not read.
CONTRACT_FORMAT_VERSION = 1


class FieldType(StrEnum):
    """JSON type of a value on the wire. ANY: the parser found none, so types are not compared."""

    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"
    ANY = "any"


class UnknownFieldBehaviour(StrEnum):
    """What a schema does with fields it does not declare: reject, drop or keep them."""

    FORBID = "forbid"
    IGNORE = "ignore"
    ALLOW = "allow"


class TemporalKind(StrEnum):
    DATETIME = "datetime"
    DATE = "date"
    TIME = "time"


class Timezone(StrEnum):
    NAIVE = "naive"
    AWARE = "aware"


def _drop_unset(items: list[tuple[str, Any]]) -> dict[str, Any]:
    """Leave out None and False, to keep the stored JSON short."""
    return {key: value for key, value in items if value is not None and value is not False}


@dataclasses.dataclass(frozen=True)
class TemporalFormat:
    """Wire format of a datetime, date or time.

    format: "iso", "rfc", "timestamp", "timestamp_ms" or a strftime pattern.
    timezone: for datetimes, the only kind sent or accepted; None means both.
    """

    kind: TemporalKind
    format: str
    timezone: Timezone | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemporalFormat:
        timezone = Timezone(data["timezone"]) if "timezone" in data else None
        return cls(TemporalKind(data["kind"]), data["format"], timezone)


@dataclasses.dataclass
class ContractField:
    """A property, an array item or a map value.

    An object has ``fields``, a map ``values``; with neither it is an open map, which accepts
    anything. ``numeric_type`` is the type of a number sent as a string, as in "12.50".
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
    numeric_type: FieldType | None = None

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self, dict_factory=_drop_unset)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractField:
        field_type = FieldType(data["type"])
        fields = {name: cls.from_dict(child) for name, child in data.get("fields", {}).items()}
        return cls(
            type=field_type,
            is_required=data.get("is_required", False),
            is_nullable=data.get("is_nullable", False),
            allowed_values=data.get("allowed_values"),
            fields=fields if "fields" in data else None,
            unknown=UnknownFieldBehaviour(data["unknown"]) if "unknown" in data else None,
            items=cls.from_dict(data["items"]) if "items" in data else None,
            values=cls.from_dict(data["values"]) if "values" in data else None,
            temporal=TemporalFormat.from_dict(data["temporal"]) if "temporal" in data else None,
            numeric_type=FieldType(data["numeric_type"]) if "numeric_type" in data else None,
        )


@dataclasses.dataclass(frozen=True)
class ContractKey:
    """Where a contract lives in the store. Only the topic may contain slashes."""

    topic: str
    role: Role
    repository: str
    class_name: str

    def __str__(self) -> str:
        return f"{self.topic}/{self.role}/{self.repository}/{self.class_name}.json"

    @classmethod
    def parse(cls, key: str) -> ContractKey | None:
        """Return None when *key* is not a contract key."""
        parts = key.removesuffix(".json").rsplit("/", 3)
        if not key.endswith(".json") or len(parts) != 4 or "" in parts:
            return None
        topic, role, repository, class_name = parts
        if role not in Role:
            return None
        return cls(topic, Role(role), repository, class_name)


@dataclasses.dataclass
class ContractSchema:
    """A contract published by one participant. ``payload`` is the message itself, an object."""

    topic: str
    role: Role
    repository: str
    class_name: str
    payload: ContractField
    message_type: str | None = None

    def is_counterpart_of(self, other: ContractSchema) -> bool:
        """Tell whether one side reads what the other sends. No message type means every type."""
        if self.topic != other.topic or self.role is other.role:
            return False
        message_types = [self.message_type, other.message_type]
        return None in message_types or self.message_type == other.message_type

    def to_store_key(self) -> str:
        return str(ContractKey(self.topic, self.role, self.repository, self.class_name))

    def to_dict(self) -> dict[str, Any]:
        contract = dataclasses.asdict(self, dict_factory=_drop_unset)
        return {"format_version": CONTRACT_FORMAT_VERSION, **contract}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractSchema:
        format_version = data.get("format_version")
        if format_version != CONTRACT_FORMAT_VERSION:
            raise UnsupportedContractFormatError(
                f"Contract {data['topic']}/{data['role']}/{data['repository']}/"
                f"{data['class_name']} uses format version {format_version}, but this version"
                f" of contract-warden reads only version {CONTRACT_FORMAT_VERSION}."
                " Republish it with `contract-warden publish-contracts`."
            )
        return cls(
            topic=data["topic"],
            role=Role(data["role"]),
            repository=data["repository"],
            class_name=data["class_name"],
            payload=ContractField.from_dict(data["payload"]),
            message_type=data.get("message_type"),
        )
