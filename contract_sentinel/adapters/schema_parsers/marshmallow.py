from __future__ import annotations

import dataclasses
import logging
from typing import TYPE_CHECKING, Any

from contract_sentinel.adapters.schema_parsers.parser import SchemaParser
from contract_sentinel.domain.participant import Role, get_contract_meta
from contract_sentinel.domain.schema import (
    ContractField,
    ContractSchema,
    FieldType,
    UnknownFieldBehaviour,
)

if TYPE_CHECKING:
    import types

    import marshmallow.fields as mmf
    from marshmallow import Schema

logger = logging.getLogger(__name__)

# DateTime formats sent as epoch numbers instead of ISO strings.
_TIMESTAMP_FORMATS = ("timestamp", "timestamp_ms")

_JSON_TYPE_BY_PYTHON_TYPE: dict[type, FieldType] = {
    str: FieldType.STRING,
    int: FieldType.INTEGER,
    float: FieldType.NUMBER,
    bool: FieldType.BOOLEAN,
}


class MarshmallowParser(SchemaParser):
    """SchemaParser backed by Marshmallow (3.x and 4.x).

    Fields without a core JSON type (Method, Function, Tuple, Raw, Constant, TimeDelta, Pluck,
    custom fields) are kept with type ANY, with a warning: presence is compared, type is not.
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
        self._schemas_in_progress: set[type] = set()
        self._unknown_policies: dict[str, UnknownFieldBehaviour] = {
            marshmallow.RAISE: UnknownFieldBehaviour.FORBID,
            marshmallow.EXCLUDE: UnknownFieldBehaviour.IGNORE,
            marshmallow.INCLUDE: UnknownFieldBehaviour.ALLOW,
        }

    def parse(self, cls: type) -> ContractSchema:
        meta = get_contract_meta(cls)
        if meta is None:
            raise ValueError(f"{cls.__name__} is not decorated with @contract.")
        # Instantiate: `unknown`, `only` / `exclude` and the load/dump field splits are
        # resolved on the instance, not the class.
        schema: Any = cls()

        return ContractSchema(
            topic=meta.topic,
            role=meta.role,
            repository=self._repository,
            class_name=cls.__name__,
            payload=self._parse_object(schema, meta.role),
        )

    def _parse_object(self, schema: Schema, role: Role) -> ContractField:
        schema_class = type(schema)
        # A schema nested inside itself (directly or through others) would recurse forever,
        # so the repeated level is left as an open object and not compared.
        if schema_class in self._schemas_in_progress:
            logger.warning(
                "Schema '%s' is recursive; its nested occurrence is not compared.",
                schema_class.__name__,
            )
            return ContractField(FieldType.OBJECT)

        self._schemas_in_progress.add(schema_class)
        try:
            # Only fields that cross the wire for this role: producers never send load_only
            # fields, and consumers reject dump_only fields as unknown on load.
            wire_fields = schema.dump_fields if role is Role.PRODUCER else schema.load_fields
            fields: dict[str, ContractField] = {}
            for name, field in wire_fields.items():
                wire_name = field.data_key if field.data_key is not None else name
                fields[wire_name] = self._build_field(
                    field, role, is_required=self._is_required(field, role)
                )
        finally:
            self._schemas_in_progress.discard(schema_class)
        return ContractField(
            FieldType.OBJECT, fields=fields, unknown=self._unknown_policy(schema.unknown)
        )

    def _is_required(self, field: mmf.Field, role: Role) -> bool:
        # Marshmallow's dump() always sends a field with a dump_default, required or not.
        if role is Role.PRODUCER and field.dump_default is not self._ma.missing:
            return True
        return field.required

    def _build_field(
        self, field: mmf.Field, role: Role, *, is_required: bool = False
    ) -> ContractField:
        resolved = self._resolve_type(field, role)
        if resolved is None:
            # Still listed, so presence, requirement and nullability are compared; only the
            # type is not.
            logger.warning(
                "Field '%s' of type '%s' has no JSON type; its type is not compared.",
                field.name,
                type(field).__name__,
            )
            resolved = ContractField(FieldType.ANY)
        # An explicit OneOf validator overrides the allowed values derived from an Enum.
        if (allowed_values := self._find_allowed_values(field.validators)) is None:
            allowed_values = resolved.allowed_values
        return dataclasses.replace(
            resolved,
            is_required=is_required,
            is_nullable=field.allow_none,
            allowed_values=allowed_values,
        )

    def _resolve_type(self, field: mmf.Field, role: Role) -> ContractField | None:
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
            return ContractField(FieldType.BOOLEAN)
        # Must precede the string check, which also matches DateTime.
        if isinstance(field, fields.DateTime) and field.format in _TIMESTAMP_FORMATS:
            return ContractField(FieldType.NUMBER)
        if isinstance(field, self._string_fields):
            return ContractField(FieldType.STRING)
        return None

    def _resolve_nested(self, field: mmf.Nested, role: Role) -> ContractField:
        # `field.schema` builds the nested instance with the field's `only` / `exclude` applied.
        nested_schema = field.schema
        nested_object = self._parse_object(nested_schema, role)
        # Nested(unknown=…) overrides the nested schema's own policy on load.
        if field.unknown is not None and nested_object.fields is not None:
            nested_object.unknown = self._unknown_policy(field.unknown)
        # Nested(many=True) and Nested(Schema(many=True)) have the same shape as List(Nested(...)).
        if field.many or nested_schema.many:
            return ContractField(FieldType.ARRAY, items=nested_object)
        return nested_object

    def _resolve_list(self, field: mmf.List, role: Role) -> ContractField:
        return ContractField(FieldType.ARRAY, items=self._build_field(field.inner, role))

    def _resolve_mapping(self, field: mmf.Mapping, role: Role) -> ContractField:
        # Keys are ignored: they are always strings in JSON. Without value_field the map is open.
        if field.value_field is None:
            return ContractField(FieldType.OBJECT)
        return ContractField(FieldType.OBJECT, values=self._build_field(field.value_field, role))

    def _resolve_enum(self, field: mmf.Enum) -> ContractField | None:
        # Marshmallow sends member names by default, member values only with by_value.
        if not field.by_value:
            names = [member.name for member in field.enum]
            return ContractField(FieldType.STRING, allowed_values=names)

        values = [member.value for member in field.enum]
        # Exact type() lookup, not isinstance: bool subclasses int but must map to "boolean".
        # Mixed or non-JSON value types have no single wire type, so the field is skipped.
        value_types = {type(value) for value in values}
        if len(value_types) != 1:
            return None
        json_type = _JSON_TYPE_BY_PYTHON_TYPE.get(value_types.pop())
        if json_type is None:
            return None
        return ContractField(json_type, allowed_values=values)

    def _resolve_number(self, field: mmf.Number) -> ContractField:
        # as_string is defined on Number, so it applies to Integer, Float and Decimal alike.
        if field.as_string:
            return ContractField(FieldType.STRING)
        if isinstance(field, self._ma.fields.Integer):
            return ContractField(FieldType.INTEGER)
        return ContractField(FieldType.NUMBER)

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
