from __future__ import annotations

import datetime as dt
import enum
import logging
from typing import Any

import marshmallow as ma
import marshmallow.validate as mv
import pytest

from contract_sentinel.adapters.schema_parsers.marshmallow import MarshmallowParser
from contract_sentinel.domain.participant import Role, contract


class _Color(enum.Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"


class _Priority(enum.Enum):
    LOW = 1
    HIGH = 2


requires_enum_field = pytest.mark.skipif(
    not hasattr(ma.fields, "Enum"), reason="fields.Enum arrived in Marshmallow 3.18"
)


class _TagSchema(ma.Schema):
    label = ma.fields.String()


def _payload(schema_class: type) -> dict[str, Any]:
    return MarshmallowParser(repository="svc").parse(schema_class).to_dict()["payload"]


def _fields(schema_class: type) -> dict[str, Any]:
    return _payload(schema_class)["fields"]


class TestMarshmallowParser:
    def test_inherited_fields_and_meta_are_part_of_the_contract(self) -> None:
        class CommonOrder(ma.Schema):
            class Meta:
                unknown = ma.EXCLUDE

            id = ma.fields.Integer(required=True)
            amount = ma.fields.Float(required=True)

        @contract(topic="orders.created", role=Role.PRODUCER)
        class SpecificOrder(CommonOrder):
            channel = ma.fields.String(required=True)
            amount = ma.fields.Decimal(as_string=True)  # overrides the parent field

        assert _payload(SpecificOrder) == {
            "type": "object",
            "fields": {
                "id": {"type": "integer", "is_required": True},
                "amount": {"type": "string"},
                "channel": {"type": "string", "is_required": True},
            },
            "unknown": "ignore",
        }

    def test_parse_rejects_a_class_that_is_not_decorated_itself(self) -> None:
        @contract(topic="orders", role=Role.PRODUCER)
        class OrderSchema(ma.Schema):
            id = ma.fields.Integer()

        class InternalOrderSchema(OrderSchema):
            pass

        with pytest.raises(ValueError, match="InternalOrderSchema is not decorated with @contract"):
            MarshmallowParser(repository="svc").parse(InternalOrderSchema)

    def test_parse_wraps_the_payload_in_the_contract_envelope(self) -> None:
        @contract(topic="orders", role=Role.PRODUCER)
        class OrderSchema(ma.Schema):
            id = ma.fields.Integer(required=True)

        assert MarshmallowParser(repository="svc").parse(OrderSchema).to_dict() == {
            "format_version": 1,
            "topic": "orders",
            "role": "producer",
            "repository": "svc",
            "class_name": "OrderSchema",
            "payload": {
                "type": "object",
                "fields": {"id": {"type": "integer", "is_required": True}},
                "unknown": "forbid",
            },
        }

    @pytest.mark.parametrize(
        ("ma_unknown", "expected"),
        [
            (ma.RAISE, "forbid"),
            (ma.EXCLUDE, "ignore"),
            (ma.INCLUDE, "allow"),
        ],
    )
    def test_unknown_policy_maps_to_expected_value(self, ma_unknown: str, expected: str) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            class Meta:
                unknown = ma_unknown

            name = ma.fields.String()

        assert _payload(MySchema)["unknown"] == expected

    def test_unknown_policy_inherited_from_parent_schema(self) -> None:
        class BaseSchema(ma.Schema):
            class Meta:
                unknown = ma.EXCLUDE

        @contract(topic="t", role=Role.PRODUCER)
        class ChildSchema(BaseSchema):
            name = ma.fields.String()

        assert _payload(ChildSchema)["unknown"] == "ignore"

    def test_required_and_nullable_flags_are_written_only_when_true(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            plain = ma.fields.String()
            required = ma.fields.String(required=True)
            nullable = ma.fields.String(allow_none=True)

        assert _fields(MySchema) == {
            "plain": {"type": "string"},
            "required": {"type": "string", "is_required": True},
            "nullable": {"type": "string", "is_nullable": True},
        }

    def test_producer_contract_omits_load_only_fields_because_they_are_never_sent(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            password = ma.fields.String(load_only=True)
            created_at = ma.fields.String(dump_only=True)

        assert list(_fields(MySchema)) == ["created_at"]

    def test_consumer_contract_omits_dump_only_fields_because_they_are_never_read(self) -> None:
        @contract(topic="t", role=Role.CONSUMER)
        class MySchema(ma.Schema):
            password = ma.fields.String(load_only=True)
            created_at = ma.fields.String(dump_only=True)

        assert list(_fields(MySchema)) == ["password"]

    def test_nested_schema_omits_fields_that_do_not_cross_the_wire_for_the_role(self) -> None:
        class AddressSchema(ma.Schema):
            street = ma.fields.String()
            geo_hash = ma.fields.String(load_only=True)

        @contract(topic="t", role=Role.PRODUCER)
        class PersonSchema(ma.Schema):
            address = ma.fields.Nested(AddressSchema)

        assert list(_fields(PersonSchema)["address"]["fields"]) == ["street"]

    def test_data_key_is_used_as_wire_name(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            order_id = ma.fields.String(data_key="orderId")

        assert list(_fields(MySchema)) == ["orderId"]

    def test_defaults_are_not_part_of_the_contract(self) -> None:
        @contract(topic="t", role=Role.CONSUMER)
        class MySchema(ma.Schema):
            status = ma.fields.String(load_default="active")
            tags = ma.fields.List(ma.fields.String(), load_default=list)
            label = ma.fields.String(dump_default="unknown")

        assert _fields(MySchema) == {
            "status": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "label": {"type": "string"},
        }

    def test_basic_fields_map_to_core_json_types(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class SimpleSchema(ma.Schema):
            f_integer = ma.fields.Integer()
            f_float = ma.fields.Float()
            f_decimal = ma.fields.Decimal()
            f_boolean = ma.fields.Boolean()
            f_string = ma.fields.String()

        assert _fields(SimpleSchema) == {
            "f_integer": {"type": "integer"},
            "f_float": {"type": "number"},
            "f_decimal": {"type": "number"},
            "f_boolean": {"type": "boolean"},
            "f_string": {"type": "string"},
        }

    @pytest.mark.parametrize(
        "number_field",
        [ma.fields.Integer, ma.fields.Float, ma.fields.Decimal],
    )
    def test_number_field_with_as_string_maps_to_string(self, number_field: type) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            amount = number_field(as_string=True)

        assert _fields(MySchema)["amount"] == {"type": "string"}

    @pytest.mark.parametrize("timestamp_format", ["timestamp", "timestamp_ms"])
    def test_datetime_with_timestamp_format_maps_to_number(self, timestamp_format: str) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            created_at = ma.fields.DateTime(format=timestamp_format)

        assert _fields(MySchema)["created_at"] == {
            "type": "number",
            "temporal": {"kind": "datetime", "format": timestamp_format},
        }

    def test_semantic_string_fields_normalize_to_plain_string(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class StringLikeSchema(ma.Schema):
            f_email = ma.fields.Email()
            f_url = ma.fields.URL()
            f_uuid = ma.fields.UUID()
            f_ipv4 = ma.fields.IPv4()
            f_ipv6 = ma.fields.IPv6()
            f_ip = ma.fields.IP()
            f_ipv4interface = ma.fields.IPv4Interface()
            f_ipv6interface = ma.fields.IPv6Interface()
            f_ipinterface = ma.fields.IPInterface()

        fields = _fields(StringLikeSchema)

        assert len(fields) == 9
        assert all(field == {"type": "string"} for field in fields.values())

    def test_temporal_fields_are_strings_with_their_kind_and_format(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class TemporalSchema(ma.Schema):
            f_datetime = ma.fields.DateTime()
            f_date = ma.fields.Date()
            f_time = ma.fields.Time()
            f_pattern = ma.fields.DateTime(format="%d/%m/%Y %H:%M")
            f_iso8601 = ma.fields.DateTime(format="iso8601")
            f_rfc822 = ma.fields.DateTime(format="rfc822")

        assert {name: field["temporal"] for name, field in _fields(TemporalSchema).items()} == {
            "f_datetime": {"kind": "datetime", "format": "iso"},
            "f_date": {"kind": "date", "format": "iso"},
            "f_time": {"kind": "time", "format": "iso"},
            "f_pattern": {"kind": "datetime", "format": "%d/%m/%Y %H:%M"},
            "f_iso8601": {"kind": "datetime", "format": "iso"},
            "f_rfc822": {"kind": "datetime", "format": "rfc"},
        }
        assert all(field["type"] == "string" for field in _fields(TemporalSchema).values())

    def test_temporal_format_falls_back_to_the_schema_meta_options(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MetaFormatSchema(ma.Schema):
            class Meta:
                datetimeformat = "%Y-%m-%dT%H:%M:%S+00:00"
                dateformat = "%d.%m.%Y"

            created_at = ma.fields.DateTime()
            day = ma.fields.Date()
            stamps = ma.fields.List(ma.fields.DateTime())
            own = ma.fields.DateTime(format="rfc")

        fields = _fields(MetaFormatSchema)

        assert fields["created_at"]["temporal"]["format"] == "%Y-%m-%dT%H:%M:%S+00:00"
        assert fields["day"]["temporal"]["format"] == "%d.%m.%Y"
        assert fields["stamps"]["items"]["temporal"]["format"] == "%Y-%m-%dT%H:%M:%S+00:00"
        assert fields["own"]["temporal"]["format"] == "rfc"

    @pytest.mark.parametrize(
        ("field", "role", "timezone"),
        [
            (ma.fields.DateTime(), Role.PRODUCER, None),
            (ma.fields.DateTime(), Role.CONSUMER, None),
            (ma.fields.NaiveDateTime(), Role.PRODUCER, "naive"),
            (ma.fields.NaiveDateTime(), Role.CONSUMER, "naive"),
            (ma.fields.NaiveDateTime(timezone=dt.UTC), Role.PRODUCER, "naive"),
            (ma.fields.NaiveDateTime(timezone=dt.UTC), Role.CONSUMER, None),
            (ma.fields.AwareDateTime(), Role.PRODUCER, "aware"),
            (ma.fields.AwareDateTime(), Role.CONSUMER, "aware"),
            (ma.fields.AwareDateTime(default_timezone=dt.UTC), Role.PRODUCER, "aware"),
            (ma.fields.AwareDateTime(default_timezone=dt.UTC), Role.CONSUMER, None),
        ],
    )
    def test_timezone_is_what_a_producer_sends_and_the_only_one_a_consumer_accepts(
        self, field: ma.fields.Field, role: Role, timezone: str | None
    ) -> None:
        schema_class = type("TimezoneSchema", (ma.Schema,), {"created_at": field})
        contract(topic="t", role=role)(schema_class)

        assert _fields(schema_class)["created_at"]["temporal"].get("timezone") == timezone

    def test_unsupported_fields_are_kept_untyped_with_a_warning(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        class _CustomField(ma.fields.Field):
            pass

        @contract(topic="t", role=Role.PRODUCER)
        class MixedSchema(ma.Schema):
            id = ma.fields.Integer(required=True)
            coords = ma.fields.Tuple(tuple_fields=(ma.fields.Float(), ma.fields.Float()))
            full_name = ma.fields.Method("get_full_name")
            label = ma.fields.Function(lambda obj: str(obj))
            payload = ma.fields.Raw()
            version = ma.fields.Constant("v1")
            ttl = ma.fields.TimeDelta()
            custom = _CustomField()
            bad_list = ma.fields.List(ma.fields.Raw())
            bad_dict = ma.fields.Dict(keys=ma.fields.String(), values=ma.fields.Raw())
            plucked = ma.fields.Pluck(_TagSchema, "label")

            def get_full_name(self, obj: object) -> str:
                return str(obj)

        with caplog.at_level(
            logging.WARNING, logger="contract_sentinel.adapters.schema_parsers.marshmallow"
        ):
            fields = _fields(MixedSchema)

        assert fields == {
            "id": {"type": "integer", "is_required": True},
            "coords": {"type": "any"},
            "full_name": {"type": "any"},
            "label": {"type": "any"},
            "payload": {"type": "any"},
            # Constant sets a dump_default, so it is always sent.
            "version": {"type": "any", "is_required": True},
            "ttl": {"type": "any"},
            "custom": {"type": "any"},
            "bad_list": {"type": "array", "items": {"type": "any"}},
            "bad_dict": {"type": "object", "values": {"type": "any"}},
            "plucked": {"type": "any"},
        }
        assert len(caplog.records) == 10

    def test_producer_field_with_dump_default_is_required(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            status = ma.fields.String(dump_default="new")

        assert _fields(MySchema) == {"status": {"type": "string", "is_required": True}}

    def test_nested_unknown_overrides_the_nested_schema_policy(self) -> None:
        @contract(topic="t", role=Role.CONSUMER)
        class MySchema(ma.Schema):
            tag = ma.fields.Nested(_TagSchema, unknown=ma.EXCLUDE)
            tags = ma.fields.Nested(_TagSchema, many=True, unknown=ma.INCLUDE)

        fields = _fields(MySchema)

        assert fields["tag"]["unknown"] == "ignore"
        assert fields["tags"]["items"]["unknown"] == "allow"

    def test_nested_schema_produces_object_with_fields(self) -> None:
        class AddressSchema(ma.Schema):
            street = ma.fields.String(required=True)
            city = ma.fields.String(required=True)

        @contract(topic="t", role=Role.PRODUCER)
        class PersonSchema(ma.Schema):
            address = ma.fields.Nested(AddressSchema, required=True)

        assert _fields(PersonSchema)["address"] == {
            "type": "object",
            "is_required": True,
            "fields": {
                "street": {"type": "string", "is_required": True},
                "city": {"type": "string", "is_required": True},
            },
            "unknown": "forbid",
        }

    def test_list_of_nested_and_nested_many_produce_the_same_array_of_objects(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class EventSchema(ma.Schema):
            as_list = ma.fields.List(ma.fields.Nested(_TagSchema))
            as_many = ma.fields.Nested(_TagSchema, many=True)
            as_many_schema = ma.fields.Nested(_TagSchema(many=True))

        array_of_tags = {
            "type": "array",
            "items": {
                "type": "object",
                "fields": {"label": {"type": "string"}},
                "unknown": "forbid",
            },
        }
        assert _fields(EventSchema) == {
            "as_list": array_of_tags,
            "as_many": array_of_tags,
            "as_many_schema": array_of_tags,
        }

    def test_recursive_schema_leaves_the_repeated_level_as_an_open_object(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class TreeSchema(ma.Schema):
            name = ma.fields.String()
            children = ma.fields.List(ma.fields.Nested(lambda: TreeSchema()))

        with caplog.at_level(
            logging.WARNING, logger="contract_sentinel.adapters.schema_parsers.marshmallow"
        ):
            fields = _fields(TreeSchema)

        assert fields == {
            "name": {"type": "string"},
            "children": {"type": "array", "items": {"type": "object"}},
        }
        assert caplog.messages == [
            "Schema 'TreeSchema' is recursive; its nested occurrence is not compared."
        ]

    def test_nested_schema_unknown_policy_is_carried_through(self) -> None:
        class TagsSchema(ma.Schema):
            class Meta:
                unknown = ma.INCLUDE

            label = ma.fields.String()

        @contract(topic="t", role=Role.PRODUCER)
        class EventSchema(ma.Schema):
            tags = ma.fields.Nested(TagsSchema)

        assert _fields(EventSchema)["tags"]["unknown"] == "allow"

    def test_nested_only_restricts_fields_to_specified_subset(self) -> None:
        class AddressSchema(ma.Schema):
            street = ma.fields.String()
            city = ma.fields.String()
            postcode = ma.fields.String()

        @contract(topic="t", role=Role.PRODUCER)
        class PersonSchema(ma.Schema):
            address = ma.fields.Nested(AddressSchema, only=["city"])

        assert list(_fields(PersonSchema)["address"]["fields"]) == ["city"]

    def test_list_and_dict_describe_their_items_and_values(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            tags = ma.fields.List(ma.fields.String())
            scores = ma.fields.Dict(keys=ma.fields.String(), values=ma.fields.Integer())
            payload = ma.fields.Dict()

        assert _fields(MySchema) == {
            "tags": {"type": "array", "items": {"type": "string"}},
            "scores": {"type": "object", "values": {"type": "integer"}},
            "payload": {"type": "object"},
        }

    def test_list_keeps_nested_list_item_type(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            matrix = ma.fields.List(ma.fields.List(ma.fields.Integer()))

        assert _fields(MySchema)["matrix"]["items"] == {
            "type": "array",
            "items": {"type": "integer"},
        }

    @requires_enum_field
    def test_list_keeps_item_allowed_values_and_nullability(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            colors = ma.fields.List(ma.fields.Enum(_Color))
            states = ma.fields.List(ma.fields.String(validate=mv.OneOf(["on", "off"])))
            notes = ma.fields.List(ma.fields.String(allow_none=True))

        items = {name: field["items"] for name, field in _fields(MySchema).items()}

        assert items == {
            "colors": {"type": "string", "allowed_values": ["RED", "GREEN", "BLUE"]},
            "states": {"type": "string", "allowed_values": ["on", "off"]},
            "notes": {"type": "string", "is_nullable": True},
        }

    def test_dict_with_nested_values_keeps_value_schema_under_values(self) -> None:
        class ItemSchema(ma.Schema):
            count = ma.fields.Integer()

        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            inventory = ma.fields.Dict(keys=ma.fields.String(), values=ma.fields.Nested(ItemSchema))

        assert _fields(MySchema)["inventory"] == {
            "type": "object",
            "values": {
                "type": "object",
                "fields": {"count": {"type": "integer"}},
                "unknown": "forbid",
            },
        }

    @requires_enum_field
    def test_enum_field_allows_member_names_because_marshmallow_sends_names_by_default(
        self,
    ) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            color = ma.fields.Enum(_Color)

        assert _fields(MySchema)["color"] == {
            "type": "string",
            "allowed_values": ["RED", "GREEN", "BLUE"],
        }

    @requires_enum_field
    def test_enum_field_by_value_allows_member_values_typed_from_the_values(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            color = ma.fields.Enum(_Color, by_value=True)
            priority = ma.fields.Enum(_Priority, by_value=True)

        assert _fields(MySchema) == {
            "color": {"type": "string", "allowed_values": ["red", "green", "blue"]},
            "priority": {"type": "integer", "allowed_values": [1, 2]},
        }

    @pytest.mark.parametrize(
        "validator",
        [
            mv.OneOf(["active", "inactive"]),
            mv.And(mv.Length(min=1), mv.OneOf(["active", "inactive"])),
        ],
    )
    def test_one_of_validator_appears_as_allowed_values(self, validator: mv.Validator) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            status = ma.fields.String(validate=validator)

        assert _fields(MySchema)["status"]["allowed_values"] == ["active", "inactive"]

    def test_non_enum_validators_are_ignored(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            username = ma.fields.String(validate=mv.Length(min=1, max=10))
            score = ma.fields.Integer(validate=mv.Range(min=0, max=100))
            code = ma.fields.String(validate=mv.Regexp(r"^\d+$"))
            kind = ma.fields.String(validate=mv.Equal("active"))
            state = ma.fields.String(validate=mv.NoneOf(["deleted"]))
            colors = ma.fields.String(validate=mv.ContainsOnly(["red", "blue"]))

        assert all("allowed_values" not in field for field in _fields(MySchema).values())
