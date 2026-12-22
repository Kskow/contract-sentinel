import datetime as dt
import enum
from typing import Any

import marshmallow
import pytest
from marshmallow import Schema, fields, validate

from contract_warden.adapters.schema_parsers.marshmallow import MarshmallowParser
from contract_warden.domain.participant import Role, contract


class _Colour(enum.Enum):
    RED = "red"
    BLUE = "blue"


class _Priority(enum.Enum):
    LOW = 1
    HIGH = 2


class _Mixed(enum.Enum):
    NUMBER = 1
    TEXT = "text"


class _Holiday(enum.Enum):
    CHRISTMAS = dt.date(2026, 12, 25)


class _TagSchema(Schema):
    label = fields.String()
    colour = fields.String()


_TAG = {
    "type": "object",
    "fields": {"label": {"type": "string"}, "colour": {"type": "string"}},
    "unknown": "forbid",
}


def _parse(schema_class: type[Schema], role: Role = Role.PRODUCER) -> dict[str, Any]:
    contract("orders", role)(schema_class)
    return MarshmallowParser("svc").parse(schema_class).to_dict()["payload"]


def _parse_field(field: fields.Field, role: Role = Role.PRODUCER) -> dict[str, Any]:
    return _parse(Schema.from_dict({"value": field}), role)["fields"]["value"]


class TestSchemas:
    def test_describes_the_schema_with_its_inherited_fields_and_meta(self) -> None:
        class CommonOrder(Schema):
            class Meta:  # ty: ignore[incompatible-attribute-override]
                unknown = marshmallow.EXCLUDE

            id = fields.Integer(required=True, data_key="orderId")

        @contract(topic="orders", role=Role.PRODUCER, message_type="OrderCreated")
        class SpecificOrder(CommonOrder):
            channel = fields.String(allow_none=True)

        assert MarshmallowParser("svc").parse(SpecificOrder).to_dict() == {
            "format_version": 1,
            "topic": "orders",
            "role": "producer",
            "repository": "svc",
            "class_name": "SpecificOrder",
            "payload": {
                "type": "object",
                "fields": {
                    "orderId": {"type": "integer", "is_required": True},
                    "channel": {"type": "string", "is_nullable": True},
                },
                "unknown": "ignore",
            },
            "message_type": "OrderCreated",
        }

    def test_rejects_a_class_that_is_not_decorated_itself(self) -> None:
        with pytest.raises(ValueError, match="_TagSchema is not decorated with @contract"):
            MarshmallowParser("svc").parse(_TagSchema)

    def test_lists_only_fields_that_cross_the_wire_for_the_role(self) -> None:
        class UserSchema(Schema):
            password = fields.String(load_only=True)
            created_at = fields.String(dump_only=True)

        assert list(_parse(UserSchema, Role.PRODUCER)["fields"]) == ["created_at"]
        assert list(_parse(UserSchema, Role.CONSUMER)["fields"]) == ["password"]

    def test_a_field_with_a_dump_default_is_always_sent(self) -> None:
        field = fields.String(dump_default="new")

        assert _parse_field(field, Role.PRODUCER) == {"type": "string", "is_required": True}
        assert _parse_field(field, Role.CONSUMER) == {"type": "string"}


class TestFieldTypes:
    @pytest.mark.parametrize(
        ("field", "expected_type"),
        [
            (fields.String(), "string"),
            (fields.Email(), "string"),
            (fields.UUID(), "string"),
            (fields.IP(), "string"),
            (fields.IPInterface(), "string"),
            (fields.Integer(), "integer"),
            (fields.Float(), "number"),
            (fields.Decimal(), "number"),
            (fields.Boolean(), "boolean"),
        ],
    )
    def test_maps_fields_to_json_types(self, field: fields.Field, expected_type: str) -> None:
        assert _parse_field(field) == {"type": expected_type}

    def test_a_consumer_reads_a_number_with_or_without_as_string(self) -> None:
        field = fields.Decimal(as_string=True)

        assert _parse_field(field, Role.PRODUCER) == {"type": "string", "numeric_type": "number"}
        assert _parse_field(field, Role.CONSUMER) == {"type": "number"}

    @pytest.mark.parametrize(
        "field",
        [
            fields.Raw(),
            fields.TimeDelta(),
            fields.Tuple([fields.String()]),
            fields.Pluck(_TagSchema, "label"),
            fields.Enum(_Mixed, by_value=True),
            fields.Enum(_Holiday, by_value=True),
        ],
    )
    def test_a_field_without_a_json_type_is_untyped(self, field: fields.Field) -> None:
        assert _parse_field(field) == {"type": "any"}

    def test_describes_the_items_of_a_list(self) -> None:
        field = fields.List(fields.String(allow_none=True))

        assert _parse_field(field) == {
            "type": "array",
            "items": {"type": "string", "is_nullable": True},
        }

    def test_describes_the_values_of_a_dict(self) -> None:
        field = fields.Dict(keys=fields.String(), values=fields.Integer())

        assert _parse_field(field) == {"type": "object", "values": {"type": "integer"}}

    def test_a_dict_without_values_is_an_open_map(self) -> None:
        assert _parse_field(fields.Dict()) == {"type": "object"}


class TestNestedSchemas:
    def test_describes_a_nested_schema(self) -> None:
        assert _parse_field(fields.Nested(_TagSchema)) == _TAG

    @pytest.mark.parametrize(
        "field",
        [
            fields.List(fields.Nested(_TagSchema)),
            fields.Nested(_TagSchema, many=True),
            fields.Nested(_TagSchema(), many=True),
            fields.Nested(_TagSchema(many=True)),
        ],
    )
    def test_many_nested_schemas_are_an_array(self, field: fields.Field) -> None:
        assert _parse_field(field) == {"type": "array", "items": _TAG}

    def test_applies_the_only_option(self) -> None:
        field = fields.Nested(_TagSchema, only=["label"])

        assert list(_parse_field(field)["fields"]) == ["label"]

    @pytest.mark.parametrize(
        ("field", "expected"),
        [
            (fields.Nested(_TagSchema, unknown=marshmallow.RAISE), "forbid"),
            (fields.Nested(_TagSchema, unknown=marshmallow.EXCLUDE), "ignore"),
            (fields.Nested(_TagSchema, unknown=marshmallow.INCLUDE), "allow"),
        ],
    )
    def test_the_unknown_option_overrides_the_nested_schema(
        self, field: fields.Field, expected: str
    ) -> None:
        assert _parse_field(field)["unknown"] == expected

    def test_describes_a_schema_nested_twice(self) -> None:
        class OrderSchema(Schema):
            main_tag = fields.Nested(_TagSchema)
            other_tag = fields.Nested(_TagSchema)

        assert _parse(OrderSchema)["fields"] == {"main_tag": _TAG, "other_tag": _TAG}

    def test_a_schema_nested_in_itself_is_an_open_object(self) -> None:
        class TreeSchema(Schema):
            children = fields.List(fields.Nested("TreeSchema", unknown=marshmallow.EXCLUDE))

        assert _parse(TreeSchema)["fields"] == {
            "children": {"type": "array", "items": {"type": "object"}}
        }


class TestAllowedValues:
    def test_an_enum_is_sent_by_name(self) -> None:
        assert _parse_field(fields.Enum(_Colour)) == {
            "type": "string",
            "allowed_values": ["RED", "BLUE"],
        }

    def test_an_enum_by_value_has_the_type_of_its_values(self) -> None:
        assert _parse_field(fields.Enum(_Priority, by_value=True)) == {
            "type": "integer",
            "allowed_values": [1, 2],
        }

    @pytest.mark.parametrize(
        "validator",
        [
            validate.OneOf(["on", "off"]),
            validate.And(validate.Length(min=1), validate.OneOf(["on", "off"])),
            [validate.And(validate.Length(min=1)), validate.OneOf(["on", "off"])],
        ],
    )
    def test_reads_the_choices_of_one_of(
        self, validator: validate.Validator | list[validate.Validator]
    ) -> None:
        field = fields.String(validate=validator)

        assert _parse_field(field) == {"type": "string", "allowed_values": ["on", "off"]}

    @pytest.mark.parametrize("validator", [validate.Length(1), validate.ContainsOnly(["on"])])
    def test_ignores_other_validators(self, validator: validate.Validator) -> None:
        assert _parse_field(fields.String(validate=validator)) == {"type": "string"}


class TestTemporalFields:
    @pytest.mark.parametrize(
        ("field", "expected"),
        [
            (fields.DateTime(), {"kind": "datetime", "format": "iso"}),
            (fields.Date(), {"kind": "date", "format": "iso"}),
            (fields.Time(), {"kind": "time", "format": "iso"}),
            (fields.DateTime(format="%d/%m/%Y"), {"kind": "datetime", "format": "%d/%m/%Y"}),
            (fields.DateTime(format="iso8601"), {"kind": "datetime", "format": "iso"}),
            (fields.DateTime(format="rfc822"), {"kind": "datetime", "format": "rfc"}),
        ],
    )
    def test_describes_the_format_of_a_string(
        self, field: fields.Field, expected: dict[str, str]
    ) -> None:
        assert _parse_field(field) == {"type": "string", "temporal": expected}

    @pytest.mark.parametrize("timestamp", ["timestamp", "timestamp_ms"])
    def test_a_timestamp_is_a_number(self, timestamp: str) -> None:
        assert _parse_field(fields.DateTime(format=timestamp)) == {
            "type": "number",
            "temporal": {"kind": "datetime", "format": timestamp},
        }

    def test_uses_the_format_in_meta(self) -> None:
        class EventSchema(Schema):
            class Meta:  # ty: ignore[incompatible-attribute-override]
                datetimeformat = "%Y-%m-%d"

            created_at = fields.DateTime()

        created_at = _parse(EventSchema)["fields"]["created_at"]

        assert created_at["temporal"]["format"] == "%Y-%m-%d"

    @pytest.mark.parametrize(
        ("field", "timezone"),
        [
            (fields.NaiveDateTime(), "naive"),
            (fields.NaiveDateTime(timezone=dt.UTC), "naive"),
            (fields.AwareDateTime(), "aware"),
            (fields.AwareDateTime(default_timezone=dt.UTC), "aware"),
        ],
    )
    def test_a_producer_sends_the_timezone_it_declares(
        self, field: fields.Field, timezone: str
    ) -> None:
        assert _parse_field(field, Role.PRODUCER)["temporal"]["timezone"] == timezone

    @pytest.mark.parametrize(
        ("field", "timezone"),
        [(fields.NaiveDateTime(), "naive"), (fields.AwareDateTime(), "aware")],
    )
    def test_a_consumer_accepts_only_the_timezone_it_declares(
        self, field: fields.Field, timezone: str
    ) -> None:
        assert _parse_field(field, Role.CONSUMER)["temporal"]["timezone"] == timezone

    @pytest.mark.parametrize(
        "field",
        [fields.NaiveDateTime(timezone=dt.UTC), fields.AwareDateTime(default_timezone=dt.UTC)],
    )
    def test_a_consumer_that_converts_timezones_accepts_both(self, field: fields.Field) -> None:
        assert "timezone" not in _parse_field(field, Role.CONSUMER)["temporal"]
