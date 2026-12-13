from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from contract_sentinel.adapters.schema_parsers.parser import ResolvedFieldType, SchemaParser
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.schema import (
    ContractField,
    ContractSchema,
    UnknownFieldBehaviour,
)

if TYPE_CHECKING:
    import types

    import marshmallow.fields as mmf
    from marshmallow import Schema

logger = logging.getLogger(__name__)

# DateTime formats sent as epoch numbers instead of ISO strings.
_TIMESTAMP_FORMATS = ("timestamp", "timestamp_ms")

_JSON_TYPE_BY_PYTHON_TYPE: dict[type, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
}


class MarshmallowParser(SchemaParser):
    """SchemaParser backed by Marshmallow (3.x and 4.x).

    Fields without a core JSON type (Method, Function, Tuple, Raw, Constant, TimeDelta, Pluck,
    custom fields) are skipped with a warning.
    """

    def __init__(self, repository: str) -> None:
        # Imported here because marshmallow is an optional extra. The submodule import is
        # required for `self._ma.validate` to resolve.
        import marshmallow
        import marshmallow.validate

        self._repository = repository
        self._ma: types.ModuleType = marshmallow
        # Subclasses (Email, URL, IPv4, NaiveDateTime, …) are covered by their parent.
        # UUID, Date and Time are listed separately: in Marshmallow 4 they no longer inherit
        # from String / DateTime.
        self._string_fields: tuple[type, ...] = (
            marshmallow.fields.String,
            marshmallow.fields.UUID,
            marshmallow.fields.DateTime,
            marshmallow.fields.Date,
            marshmallow.fields.Time,
            marshmallow.fields.IP,
            marshmallow.fields.IPInterface,
        )
        self._unknown_policies: dict[str, UnknownFieldBehaviour] = {
            marshmallow.RAISE: UnknownFieldBehaviour.FORBID,
            marshmallow.EXCLUDE: UnknownFieldBehaviour.IGNORE,
            marshmallow.INCLUDE: UnknownFieldBehaviour.ALLOW,
        }

    def parse(self, cls: type) -> ContractSchema:
        meta = cls.__contract__  # type: ignore[attr-defined]  # set by @contract decorator
        # Instantiate: `unknown`, `only` / `exclude` and the load/dump field splits are
        # resolved on the instance, not the class.
        schema: Any = cls()

        return ContractSchema(
            topic=meta.topic,
            role=meta.role.value,
            repository=self._repository,
            class_name=cls.__name__,
            unknown=self._unknown_policy(schema.unknown),
            fields=self._parse_fields(schema, meta.role),
        )

    def _parse_fields(self, schema: Schema, role: Role) -> list[ContractField]:
        # Only fields that cross the wire for this role: producers never send load_only fields,
        # and consumers reject dump_only fields as unknown on load.
        wire_fields = schema.dump_fields if role is Role.PRODUCER else schema.load_fields
        parsed_fields: list[ContractField] = []
        for name, field in wire_fields.items():
            parsed_field = self._parse_field(name, field, role)
            if parsed_field is not None:
                parsed_fields.append(parsed_field)
        return parsed_fields

    def _parse_field(self, name: str, field: mmf.Field, role: Role) -> ContractField | None:
        wire_name = field.data_key if field.data_key is not None else name
        resolved = self._resolve_type(field, role)
        if resolved is None:
            logger.warning(
                "Skipping unsupported field '%s' of type '%s'.",
                wire_name,
                type(field).__name__,
            )
            return None

        metadata = resolved.metadata or {}
        # An explicit OneOf validator overrides the allowed values derived from an Enum.
        allowed_values = self._find_allowed_values(field.validators)
        if allowed_values is not None:
            metadata["allowed_values"] = allowed_values

        return ContractField(
            name=wire_name,
            type=resolved.type,
            is_required=field.required,
            is_nullable=field.allow_none,
            fields=resolved.fields,
            unknown=resolved.unknown,
            metadata=metadata or None,
        )

    def _resolve_type(self, field: mmf.Field, role: Role) -> ResolvedFieldType | None:
        fields = self._ma.fields
        # Must precede Nested: Pluck subclasses it but sends a single value, not an object.
        if isinstance(field, fields.Pluck):
            return None
        if isinstance(field, fields.Nested):
            return self._resolve_nested(field, role)
        if isinstance(field, fields.List):
            return self._resolve_list(field, role)
        if isinstance(field, fields.Mapping):
            return self._resolve_mapping(field, role)
        if isinstance(field, fields.Enum):
            return self._resolve_enum(field)
        if isinstance(field, fields.Number):
            return self._resolve_number(field)
        if isinstance(field, fields.Boolean):
            return ResolvedFieldType("boolean")
        # Must precede the string check, which also matches DateTime.
        if isinstance(field, fields.DateTime) and field.format in _TIMESTAMP_FORMATS:
            return ResolvedFieldType("number")
        if isinstance(field, self._string_fields):
            return ResolvedFieldType("string")
        return None

    def _resolve_nested(self, field: mmf.Nested, role: Role) -> ResolvedFieldType:
        # `field.schema` builds the nested instance with the field's `only` / `exclude` applied.
        nested_schema: Any = field.schema
        return ResolvedFieldType(
            "array" if field.many else "object",
            fields=self._parse_fields(nested_schema, role),
            unknown=self._unknown_policy(nested_schema.unknown),
        )

    def _resolve_list(self, field: mmf.List, role: Role) -> ResolvedFieldType | None:
        item = self._resolve_type(field.inner, role)
        if item is None:
            return None
        # An array of objects carries the item's fields on the array itself (same shape as
        # Nested(many=True)); only the item type of a primitive array is kept.
        if item.fields is not None:
            return ResolvedFieldType("array", fields=item.fields, unknown=item.unknown)
        return ResolvedFieldType("array", metadata={"item_type": item.type})

    def _resolve_mapping(self, field: mmf.Mapping, role: Role) -> ResolvedFieldType | None:
        # A missing key_field / value_field means "any", so nothing is recorded for it.
        metadata: dict[str, Any] = {}
        value_fields: list[ContractField] | None = None
        value_unknown: UnknownFieldBehaviour | None = None

        if field.key_field is not None:
            key = self._resolve_type(field.key_field, role)
            if key is None:
                return None
            metadata["key_type"] = key.type

        if field.value_field is not None:
            value = self._resolve_type(field.value_field, role)
            if value is None:
                return None
            # Known limitation: object values reuse `fields`, so this map looks the same as a
            # Nested object with that schema (todo.md, item 1).
            if value.fields is not None:
                value_fields = value.fields
                value_unknown = value.unknown
            else:
                metadata["value_type"] = value.type

        return ResolvedFieldType(
            "object",
            fields=value_fields,
            unknown=value_unknown,
            metadata=metadata or None,
        )

    def _resolve_enum(self, field: mmf.Enum) -> ResolvedFieldType | None:
        # Marshmallow sends member names by default, member values only with by_value.
        if not field.by_value:
            names = [member.name for member in field.enum]
            return ResolvedFieldType("string", metadata={"allowed_values": names})

        values = [member.value for member in field.enum]
        # Exact type() lookup, not isinstance: bool subclasses int but must map to "boolean".
        # Mixed or non-JSON value types have no single wire type, so the field is skipped.
        value_types = {type(value) for value in values}
        if len(value_types) != 1:
            return None
        json_type = _JSON_TYPE_BY_PYTHON_TYPE.get(value_types.pop())
        if json_type is None:
            return None
        return ResolvedFieldType(json_type, metadata={"allowed_values": values})

    def _resolve_number(self, field: mmf.Number) -> ResolvedFieldType:
        # as_string is defined on Number, so it applies to Integer, Float and Decimal alike.
        if field.as_string:
            return ResolvedFieldType("string")
        if isinstance(field, self._ma.fields.Integer):
            return ResolvedFieldType("integer")
        return ResolvedFieldType("number")

    def _find_allowed_values(self, validators: list[Any]) -> list[Any] | None:
        # Returns the first OneOf found, searching inside And() combinators too.
        validate = self._ma.validate
        for validator in validators:
            if isinstance(validator, validate.And):
                allowed_values = self._find_allowed_values(validator.validators)
                if allowed_values is not None:
                    return allowed_values
            # ContainsOnly subclasses OneOf but constrains list contents, not a single value.
            elif isinstance(validator, validate.OneOf) and not isinstance(
                validator, validate.ContainsOnly
            ):
                return list(validator.choices)
        return None

    def _unknown_policy(self, unknown: str) -> UnknownFieldBehaviour:
        # Falls back to FORBID, the strictest policy and Marshmallow's own default (RAISE).
        return self._unknown_policies.get(unknown, UnknownFieldBehaviour.FORBID)
