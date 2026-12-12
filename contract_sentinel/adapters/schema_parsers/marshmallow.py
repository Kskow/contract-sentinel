from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from contract_sentinel.adapters.schema_parsers.parser import (
    ResolvedFieldType,
    SchemaParser,
    TypeMapEntry,
)
from contract_sentinel.domain.schema import (
    ContractField,
    ContractSchema,
    UnknownFieldBehaviour,
)

if TYPE_CHECKING:
    import types

    import marshmallow.fields as mmf

logger = logging.getLogger(__name__)


class MarshmallowParser(SchemaParser):
    """SchemaParser backed by Marshmallow (3.x and 4.x)."""

    def __init__(self, repository: str) -> None:
        import marshmallow
        import marshmallow.validate

        self._repository = repository
        self._ma: types.ModuleType = marshmallow
        self._validate = marshmallow.validate

        # Order matters: subclasses must appear before their parents.
        # Unsupported fields (Method, Function, Tuple, Raw, Constant, TimeDelta,
        # custom fields) are omitted cleanly with a warning log.
        self._type_map: list[TypeMapEntry] = [
            # Numeric
            TypeMapEntry(marshmallow.fields.Integer, "integer"),
            TypeMapEntry(marshmallow.fields.Float, "number"),
            TypeMapEntry(marshmallow.fields.Decimal, "number", resolver=self._resolve_decimal),
            # Boolean
            TypeMapEntry(marshmallow.fields.Boolean, "boolean"),
            # Collections — Dict before Mapping (subclass)
            TypeMapEntry(marshmallow.fields.Nested, "object", resolver=self._resolve_nested),
            TypeMapEntry(marshmallow.fields.List, "array", resolver=self._resolve_list),
            TypeMapEntry(marshmallow.fields.Dict, "object", resolver=self._resolve_dict),
            TypeMapEntry(marshmallow.fields.Mapping, "object", resolver=self._resolve_dict),
            # Enum — string wire type with allowed_values in metadata
            TypeMapEntry(marshmallow.fields.Enum, "string"),
            # Temporal — ISO strings on the wire (DateTime covers Naive/AwareDateTime)
            TypeMapEntry(marshmallow.fields.DateTime, "string"),
            TypeMapEntry(marshmallow.fields.Date, "string"),
            TypeMapEntry(marshmallow.fields.Time, "string"),
            # String — plain string across String, UUID, and IP* families
            TypeMapEntry(marshmallow.fields.UUID, "string"),
            TypeMapEntry(marshmallow.fields.IPInterface, "string"),
            TypeMapEntry(marshmallow.fields.IP, "string"),
            TypeMapEntry(marshmallow.fields.String, "string"),
        ]
        self._unknown_map: dict[str, UnknownFieldBehaviour] = {
            marshmallow.RAISE: UnknownFieldBehaviour.FORBID,
            marshmallow.EXCLUDE: UnknownFieldBehaviour.IGNORE,
            marshmallow.INCLUDE: UnknownFieldBehaviour.ALLOW,
        }

    def parse(self, cls: type) -> ContractSchema:
        """Introspect a ``@contract``-decorated Marshmallow schema and return a ContractSchema."""
        meta = cls.__contract__  # type: ignore[attr-defined]  # set by @contract decorator
        schema_instance: Any = cls()

        unknown = self._map_unknown(schema_instance.unknown)
        fields = [
            parsed
            for name, field in schema_instance.fields.items()
            if (parsed := self._parse_field(name, field)) is not None
        ]

        return ContractSchema(
            topic=meta.topic,
            role=meta.role.value,
            repository=self._repository,
            class_name=cls.__name__,
            unknown=unknown,
            fields=fields,
        )

    def _parse_field(self, name: str, field: mmf.Field) -> ContractField | None:
        wire_name = field.data_key if field.data_key is not None else name
        resolved = self._resolve_type(field)
        if resolved is None:
            logger.warning(
                "Skipping unsupported field '%s' of type '%s'.",
                wire_name,
                type(field).__name__,
            )
            return None

        metadata = self._build_metadata(field, resolved)

        return ContractField(
            name=wire_name,
            type=resolved.type,
            is_required=field.required,
            is_nullable=field.allow_none,
            has_default=field.load_default is not self._ma.missing,
            is_load_only=field.load_only,
            is_dump_only=field.dump_only,
            fields=resolved.fields,
            unknown=resolved.unknown,
            metadata=metadata if metadata else None,
        )

    def _build_metadata(self, field: mmf.Field, resolved: ResolvedFieldType) -> dict[str, Any]:
        metadata: dict[str, Any] = {}

        if resolved.item_type is not None:
            metadata["item_type"] = resolved.item_type

        if resolved.key_type is not None:
            metadata["key_type"] = resolved.key_type

        if resolved.value_type is not None:
            metadata["value_type"] = resolved.value_type

        if isinstance(field, self._ma.fields.Enum):
            metadata["allowed_values"] = [m.value for m in field.enum]

        metadata.update(self._extract_validators(field))

        return metadata

    def _resolve_type(self, field: mmf.Field) -> ResolvedFieldType | None:
        for entry in self._type_map:
            if isinstance(field, entry.field_class):
                if entry.resolver is not None:
                    return entry.resolver(field)
                return ResolvedFieldType(entry.json_type)
        return None

    def _resolve_decimal(self, field: mmf.Decimal) -> ResolvedFieldType:
        return ResolvedFieldType("string" if getattr(field, "as_string", False) else "number")

    def _resolve_nested(self, field: mmf.Nested) -> ResolvedFieldType:
        nested_schema: Any = field.schema
        nested_fields = [
            parsed
            for name, f in nested_schema.fields.items()
            if (parsed := self._parse_field(name, f)) is not None
        ]
        field_type = "array" if field.many else "object"
        return ResolvedFieldType(
            field_type,
            fields=nested_fields,
            unknown=self._map_unknown(nested_schema.unknown),
        )

    def _resolve_list(self, field: mmf.List) -> ResolvedFieldType | None:
        inner_resolved = self._resolve_type(field.inner)
        if inner_resolved is None:
            return None
        if inner_resolved.fields is not None:
            return ResolvedFieldType(
                "array",
                fields=inner_resolved.fields,
                unknown=inner_resolved.unknown,
            )
        return ResolvedFieldType("array", item_type=inner_resolved.type)

    def _resolve_dict(self, field: mmf.Dict) -> ResolvedFieldType | None:
        key_type: str | None = None
        value_type: str | None = None
        value_fields: list[ContractField] | None = None
        value_unknown: UnknownFieldBehaviour | None = None

        if field.key_field is not None:
            key_resolved = self._resolve_type(field.key_field)
            if key_resolved is None:
                return None
            key_type = key_resolved.type

        if field.value_field is not None:
            value_resolved = self._resolve_type(field.value_field)
            if value_resolved is None:
                return None
            if value_resolved.fields is not None:
                value_fields = value_resolved.fields
                value_unknown = value_resolved.unknown
            else:
                value_type = value_resolved.type

        return ResolvedFieldType(
            "object",
            fields=value_fields,
            unknown=value_unknown,
            key_type=key_type,
            value_type=value_type,
        )

    def _extract_validators(self, field: mmf.Field) -> dict[str, Any]:
        metadata: dict[str, Any] = {}
        for validator in field.validators:
            self._extract_single_validator(validator, metadata)
        return metadata

    def _extract_single_validator(self, validator: object, metadata: dict[str, Any]) -> None:
        if isinstance(validator, self._validate.And):
            for inner in validator.validators:
                self._extract_single_validator(inner, metadata)
        elif isinstance(validator, self._validate.OneOf) and not isinstance(
            validator, self._validate.ContainsOnly
        ):
            metadata["allowed_values"] = list(validator.choices)

    def _map_unknown(self, unknown: str) -> UnknownFieldBehaviour:
        return self._unknown_map.get(unknown, UnknownFieldBehaviour.FORBID)
