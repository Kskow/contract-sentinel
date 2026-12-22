import logging
from typing import Any

import marshmallow
from marshmallow import fields, validate

from contract_warden.adapters.schema_parsers.parser import SchemaParser
from contract_warden.domain.participant import Role, get_contract_meta
from contract_warden.domain.schema import (
    ContractField,
    ContractSchema,
    FieldType,
    TemporalFormat,
    TemporalKind,
    Timezone,
    UnknownFieldBehaviour,
)

logger = logging.getLogger(__name__)

# DateTime formats sent as epoch numbers instead of strings.
_TIMESTAMP_FORMATS = ("timestamp", "timestamp_ms")

_FORMAT_ALIASES = {"iso8601": "iso", "rfc822": "rfc"}

# UUID is listed because it stopped subclassing String in Marshmallow 4.
_STRING_FIELDS = (fields.String, fields.UUID, fields.IP, fields.IPInterface)

_ENUM_VALUE_TYPES = {
    str: FieldType.STRING,
    int: FieldType.INTEGER,
    float: FieldType.NUMBER,
    bool: FieldType.BOOLEAN,
}

_UNKNOWN_POLICIES = {
    marshmallow.RAISE: UnknownFieldBehaviour.FORBID,
    marshmallow.EXCLUDE: UnknownFieldBehaviour.IGNORE,
    marshmallow.INCLUDE: UnknownFieldBehaviour.ALLOW,
}


class MarshmallowParser(SchemaParser):
    """Parses Marshmallow 3.18+ and 4 schemas.

    A field without a JSON type (Method, Tuple, Raw, a custom field, …) gets type ANY and a warning:
    its presence is compared, its type is not.
    """

    def __init__(self, repository: str) -> None:
        self._repository = repository
        self._schemas_in_progress: set[type] = set()

    def parse(self, cls: type) -> ContractSchema:
        meta = get_contract_meta(cls)
        if meta is None:
            raise ValueError(f"{cls.__name__} is not decorated with @contract.")
        return ContractSchema(
            topic=meta.topic,
            role=meta.role,
            repository=self._repository,
            class_name=cls.__name__,
            payload=self._parse_schema(cls(), meta.role),
            message_type=meta.message_type,
        )

    def _parse_schema(self, schema: marshmallow.Schema, role: Role) -> ContractField:
        schema_class = type(schema)
        # A schema nested inside itself would recurse forever.
        if schema_class in self._schemas_in_progress:
            logger.warning(
                "Schema '%s' is recursive; its nested occurrence is not compared.",
                schema_class.__name__,
            )
            return ContractField(FieldType.OBJECT)

        # Producers never send load_only fields; consumers never read dump_only fields.
        wire_fields = schema.dump_fields if role is Role.PRODUCER else schema.load_fields
        contract_fields: dict[str, ContractField] = {}
        self._schemas_in_progress.add(schema_class)
        for name, field in wire_fields.items():
            wire_name = name if field.data_key is None else field.data_key
            contract_fields[wire_name] = self._parse_field(field, role)
            contract_fields[wire_name].is_required = self._is_required(field, role)
        self._schemas_in_progress.remove(schema_class)
        return ContractField(
            FieldType.OBJECT, fields=contract_fields, unknown=_UNKNOWN_POLICIES[schema.unknown]
        )

    def _is_required(self, field: fields.Field, role: Role) -> bool:
        # dump() always sends a field with a dump_default.
        always_sent = role is Role.PRODUCER and field.dump_default is not marshmallow.missing
        return field.required or always_sent

    def _parse_field(self, field: fields.Field, role: Role) -> ContractField:
        contract_field = self._parse_type(field, role)
        if contract_field.type is FieldType.ANY:
            logger.warning(
                "Field '%s' of type '%s' has no JSON type; its type is not compared.",
                field.name,
                type(field).__name__,
            )
        contract_field.is_nullable = field.allow_none
        one_of_choices = self._find_one_of_choices(field.validators)
        if one_of_choices is not None:
            contract_field.allowed_values = one_of_choices
        return contract_field

    def _parse_type(self, field: fields.Field, role: Role) -> ContractField:
        # Before Nested: Pluck subclasses it but sends a single value, not an object.
        if isinstance(field, fields.Pluck):
            return ContractField(FieldType.ANY)
        if isinstance(field, fields.Nested):
            return self._parse_nested(field, role)
        if isinstance(field, fields.List):
            return ContractField(FieldType.ARRAY, items=self._parse_field(field.inner, role))
        if isinstance(field, fields.Mapping):
            return self._parse_mapping(field, role)
        if isinstance(field, fields.Enum):
            return self._parse_enum(field)
        if isinstance(field, fields.Number):
            return self._parse_number(field, role)
        if isinstance(field, fields.Boolean):
            return ContractField(FieldType.BOOLEAN)
        # Before DateTime: Date and Time subclass it in Marshmallow 3.
        if isinstance(field, fields.Date):
            return self._parse_temporal(field, TemporalKind.DATE)
        if isinstance(field, fields.Time):
            return self._parse_temporal(field, TemporalKind.TIME)
        if isinstance(field, fields.DateTime):
            return self._parse_temporal(field, TemporalKind.DATETIME, self._timezone(field, role))
        if isinstance(field, _STRING_FIELDS):
            return ContractField(FieldType.STRING)
        return ContractField(FieldType.ANY)

    def _parse_nested(self, field: fields.Nested, role: Role) -> ContractField:
        # field.schema is an instance with the field's `only` / `exclude` applied.
        nested_object = self._parse_schema(field.schema, role)
        is_recursive = nested_object.fields is None
        if field.unknown is not None and not is_recursive:
            nested_object.unknown = _UNKNOWN_POLICIES[field.unknown]
        if field.many or field.schema.many:
            return ContractField(FieldType.ARRAY, items=nested_object)
        return nested_object

    def _parse_mapping(self, field: fields.Mapping, role: Role) -> ContractField:
        # Keys are ignored: they are always strings in JSON.
        if field.value_field is None:
            return ContractField(FieldType.OBJECT)
        return ContractField(FieldType.OBJECT, values=self._parse_field(field.value_field, role))

    def _parse_enum(self, field: fields.Enum) -> ContractField:
        if not field.by_value:
            names = [member.name for member in field.enum]
            return ContractField(FieldType.STRING, allowed_values=names)

        values = [member.value for member in field.enum]
        value_types = {type(value) for value in values}
        if len(value_types) == 1:
            value_type = value_types.pop()
            if value_type in _ENUM_VALUE_TYPES:
                return ContractField(_ENUM_VALUE_TYPES[value_type], allowed_values=values)
        # Mixed or non-JSON values have no single type on the wire.
        return ContractField(FieldType.ANY)

    def _parse_number(self, field: fields.Number, role: Role) -> ContractField:
        number_type = FieldType.INTEGER if isinstance(field, fields.Integer) else FieldType.NUMBER
        # as_string only changes what dump() sends: load() reads numbers and strings alike.
        if field.as_string and role is Role.PRODUCER:
            return ContractField(FieldType.STRING, numeric_type=number_type)
        return ContractField(number_type)

    def _parse_temporal(
        self,
        field: fields.DateTime | fields.Date | fields.Time,
        kind: TemporalKind,
        timezone: Timezone | None = None,
    ) -> ContractField:
        # Marshmallow resolves the format: the field's own, else the one in Meta, else "iso".
        data_format = field.format or "iso"
        data_format = _FORMAT_ALIASES.get(data_format, data_format)
        field_type = FieldType.NUMBER if data_format in _TIMESTAMP_FORMATS else FieldType.STRING
        return ContractField(field_type, temporal=TemporalFormat(kind, data_format, timezone))

    def _timezone(self, field: fields.DateTime, role: Role) -> Timezone | None:
        """What a producer sends, or all a consumer accepts. None: either."""
        is_consumer = role is Role.CONSUMER
        # A consumer given a timezone converts, so it accepts both naive and aware datetimes.
        if isinstance(field, fields.NaiveDateTime):
            return None if is_consumer and field.timezone else Timezone.NAIVE
        if isinstance(field, fields.AwareDateTime):
            return None if is_consumer and field.default_timezone else Timezone.AWARE
        return None

    def _find_one_of_choices(self, validators: list[Any]) -> list[Any] | None:
        """Return the choices of the first OneOf, searching inside And() too."""
        for validator in validators:
            if isinstance(validator, validate.And):
                choices = self._find_one_of_choices(validator.validators)
                if choices is not None:
                    return choices
            # ContainsOnly subclasses OneOf but constrains the items of a list.
            elif isinstance(validator, validate.OneOf) and not isinstance(
                validator, validate.ContainsOnly
            ):
                return list(validator.choices)
        return None
