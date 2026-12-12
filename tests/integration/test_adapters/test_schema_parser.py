from __future__ import annotations

import enum
import logging

import marshmallow as ma
import marshmallow.validate as mv
import pytest

from contract_sentinel.adapters.schema_parsers.marshmallow import MarshmallowParser
from contract_sentinel.domain.participant import Role, contract


class _Color(enum.Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"


class TestMarshmallowParser:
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

        result = MarshmallowParser(repository="svc").parse(MySchema)

        assert result.to_dict()["unknown"] == expected

    def test_unknown_policy_inherited_from_parent_schema(self) -> None:
        class BaseSchema(ma.Schema):
            class Meta:
                unknown = ma.EXCLUDE

        @contract(topic="t", role=Role.PRODUCER)
        class ChildSchema(BaseSchema):
            name = ma.fields.String()

        result = MarshmallowParser(repository="svc").parse(ChildSchema)

        assert result.to_dict()["unknown"] == "ignore"

    @pytest.mark.parametrize(("required", "expected"), [(True, True), (False, False)])
    def test_required_flag(self, required: bool, expected: bool) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            name = ma.fields.String(required=required)

        field = MarshmallowParser(repository="svc").parse(MySchema).to_dict()["fields"][0]

        assert field["is_required"] is expected

    @pytest.mark.parametrize(("allow_none", "expected"), [(True, True), (False, False)])
    def test_nullable_flag(self, allow_none: bool, expected: bool) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            name = ma.fields.String(allow_none=allow_none)

        field = MarshmallowParser(repository="svc").parse(MySchema).to_dict()["fields"][0]

        assert field["is_nullable"] is expected

    def test_load_only_field_includes_is_load_only_in_output(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            password = ma.fields.String(load_only=True)

        result = MarshmallowParser(repository="svc").parse(MySchema)
        field = result.to_dict()["fields"][0]

        assert field == {
            "name": "password",
            "type": "string",
            "is_required": False,
            "is_nullable": False,
            "is_load_only": True,
        }

    def test_dump_only_field_includes_is_dump_only_in_output(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            created_at = ma.fields.String(dump_only=True)

        result = MarshmallowParser(repository="svc").parse(MySchema)
        field = result.to_dict()["fields"][0]

        assert field == {
            "name": "created_at",
            "type": "string",
            "is_required": False,
            "is_nullable": False,
            "is_dump_only": True,
        }

    def test_data_key_is_used_as_wire_name(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            order_id = ma.fields.String(data_key="orderId")

        result = MarshmallowParser(repository="svc").parse(MySchema)
        field = result.to_dict()["fields"][0]

        assert field["name"] == "orderId"

    def test_scalar_load_default_sets_has_default_without_metadata(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            status = ma.fields.String(load_default="active")

        field = MarshmallowParser(repository="svc").parse(MySchema).to_dict()["fields"][0]

        assert field["has_default"] is True
        assert "metadata" not in field

    def test_callable_load_default_sets_has_default_without_metadata(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            tags = ma.fields.List(ma.fields.String(), load_default=list)
            status = ma.fields.String(load_default=lambda: "active")

        fields = MarshmallowParser(repository="svc").parse(MySchema).to_dict()["fields"]

        assert fields[0]["has_default"] is True
        assert fields[1]["has_default"] is True
        assert "metadata" not in fields[1]

    def test_dump_default_does_not_set_has_default_or_metadata(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            status = ma.fields.String(dump_default="test_value")

        field = MarshmallowParser(repository="svc").parse(MySchema).to_dict()["fields"][0]

        assert "has_default" not in field
        assert "metadata" not in field

    def test_basic_fields_map_to_core_json_types(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class SimpleSchema(ma.Schema):
            f_integer = ma.fields.Integer()
            f_float = ma.fields.Float()
            f_decimal = ma.fields.Decimal()
            f_decimal_str = ma.fields.Decimal(as_string=True)
            f_boolean = ma.fields.Boolean()
            f_string = ma.fields.String()

        assert MarshmallowParser(repository="svc").parse(SimpleSchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "SimpleSchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "f_integer",
                    "type": "integer",
                    "is_required": False,
                    "is_nullable": False,
                },
                {
                    "name": "f_float",
                    "type": "number",
                    "is_required": False,
                    "is_nullable": False,
                },
                {
                    "name": "f_decimal",
                    "type": "number",
                    "is_required": False,
                    "is_nullable": False,
                },
                {
                    "name": "f_decimal_str",
                    "type": "string",
                    "is_required": False,
                    "is_nullable": False,
                },
                {
                    "name": "f_boolean",
                    "type": "boolean",
                    "is_required": False,
                    "is_nullable": False,
                },
                {
                    "name": "f_string",
                    "type": "string",
                    "is_required": False,
                    "is_nullable": False,
                },
            ],
        }

    def test_temporal_and_semantic_string_fields_normalize_to_plain_string(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class StringLikeSchema(ma.Schema):
            f_naive_datetime = ma.fields.NaiveDateTime()
            f_aware_datetime = ma.fields.AwareDateTime()
            f_time = ma.fields.Time()
            f_date = ma.fields.Date()
            f_datetime = ma.fields.DateTime(format="iso")
            f_email = ma.fields.Email()
            f_url = ma.fields.URL()
            f_uuid = ma.fields.UUID()
            f_ipv4 = ma.fields.IPv4()
            f_ipv6 = ma.fields.IPv6()
            f_ip = ma.fields.IP()
            f_ipv4interface = ma.fields.IPv4Interface()
            f_ipv6interface = ma.fields.IPv6Interface()
            f_ipinterface = ma.fields.IPInterface()

        result = MarshmallowParser(repository="svc").parse(StringLikeSchema).to_dict()

        assert result["fields"] == [
            {
                "name": name,
                "type": "string",
                "is_required": False,
                "is_nullable": False,
            }
            for name in [
                "f_naive_datetime",
                "f_aware_datetime",
                "f_time",
                "f_date",
                "f_datetime",
                "f_email",
                "f_url",
                "f_uuid",
                "f_ipv4",
                "f_ipv6",
                "f_ip",
                "f_ipv4interface",
                "f_ipv6interface",
                "f_ipinterface",
            ]
        ]

    def test_unsupported_fields_are_skipped_with_warning(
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

            def get_full_name(self, obj: object) -> str:
                return str(obj)

        with caplog.at_level(
            logging.WARNING, logger="contract_sentinel.adapters.schema_parsers.marshmallow"
        ):
            result = MarshmallowParser(repository="svc").parse(MixedSchema).to_dict()

        assert result["fields"] == [
            {
                "name": "id",
                "type": "integer",
                "is_required": True,
                "is_nullable": False,
            }
        ]
        assert len(caplog.records) == 9

    def test_nested_schema_produces_object_type_with_fields(self) -> None:
        class AddressSchema(ma.Schema):
            street = ma.fields.String(required=True)
            city = ma.fields.String(required=True)

        @contract(topic="t", role=Role.PRODUCER)
        class PersonSchema(ma.Schema):
            address = ma.fields.Nested(AddressSchema, required=True)

        assert MarshmallowParser(repository="svc").parse(PersonSchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "PersonSchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "address",
                    "type": "object",
                    "is_required": True,
                    "is_nullable": False,
                    "unknown": "forbid",
                    "fields": [
                        {
                            "name": "street",
                            "type": "string",
                            "is_required": True,
                            "is_nullable": False,
                        },
                        {
                            "name": "city",
                            "type": "string",
                            "is_required": True,
                            "is_nullable": False,
                        },
                    ],
                }
            ],
        }

    def test_nested_many_produces_array_type_with_fields(self) -> None:
        class TagSchema(ma.Schema):
            label = ma.fields.String(required=True)

        @contract(topic="t", role=Role.PRODUCER)
        class EventSchema(ma.Schema):
            tags = ma.fields.Nested(TagSchema, many=True)

        assert MarshmallowParser(repository="svc").parse(EventSchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "EventSchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "tags",
                    "type": "array",
                    "is_required": False,
                    "is_nullable": False,
                    "unknown": "forbid",
                    "fields": [
                        {
                            "name": "label",
                            "type": "string",
                            "is_required": True,
                            "is_nullable": False,
                        },
                    ],
                }
            ],
        }

    def test_nested_schema_unknown_policy_is_carried_through(self) -> None:
        class TagsSchema(ma.Schema):
            class Meta:
                unknown = ma.INCLUDE

            label = ma.fields.String()

        @contract(topic="t", role=Role.PRODUCER)
        class EventSchema(ma.Schema):
            tags = ma.fields.Nested(TagsSchema)

        assert MarshmallowParser(repository="svc").parse(EventSchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "EventSchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "tags",
                    "type": "object",
                    "is_required": False,
                    "is_nullable": False,
                    "unknown": "allow",
                    "fields": [
                        {
                            "name": "label",
                            "type": "string",
                            "is_required": False,
                            "is_nullable": False,
                        },
                    ],
                }
            ],
        }

    def test_nested_only_restricts_fields_to_specified_subset(self) -> None:
        class AddressSchema(ma.Schema):
            street = ma.fields.String()
            city = ma.fields.String()
            postcode = ma.fields.String()

        @contract(topic="t", role=Role.PRODUCER)
        class PersonSchema(ma.Schema):
            address = ma.fields.Nested(AddressSchema, only=["city"])

        assert MarshmallowParser(repository="svc").parse(PersonSchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "PersonSchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "address",
                    "type": "object",
                    "is_required": False,
                    "is_nullable": False,
                    "unknown": "forbid",
                    "fields": [
                        {
                            "name": "city",
                            "type": "string",
                            "is_required": False,
                            "is_nullable": False,
                        },
                    ],
                }
            ],
        }

    def test_list_of_primitive_produces_array_with_item_type(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            tags = ma.fields.List(ma.fields.String())

        assert MarshmallowParser(repository="svc").parse(MySchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "MySchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "tags",
                    "type": "array",
                    "is_required": False,
                    "is_nullable": False,
                    "metadata": {"item_type": "string"},
                }
            ],
        }

    def test_list_of_nested_produces_array_with_fields_not_item_type(self) -> None:
        class TagSchema(ma.Schema):
            label = ma.fields.String()

        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            tags = ma.fields.List(ma.fields.Nested(TagSchema))

        assert MarshmallowParser(repository="svc").parse(MySchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "MySchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "tags",
                    "type": "array",
                    "is_required": False,
                    "is_nullable": False,
                    "unknown": "forbid",
                    "fields": [
                        {
                            "name": "label",
                            "type": "string",
                            "is_required": False,
                            "is_nullable": False,
                        },
                    ],
                }
            ],
        }

    def test_dict_with_primitive_values_captures_key_and_value_types(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            scores = ma.fields.Dict(keys=ma.fields.String(), values=ma.fields.Integer())

        assert MarshmallowParser(repository="svc").parse(MySchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "MySchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "scores",
                    "type": "object",
                    "is_required": False,
                    "is_nullable": False,
                    "metadata": {"key_type": "string", "value_type": "integer"},
                }
            ],
        }

    def test_dict_with_nested_values_captures_key_type_and_nested_fields(self) -> None:
        class ItemSchema(ma.Schema):
            count = ma.fields.Integer()

        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            inventory = ma.fields.Dict(keys=ma.fields.String(), values=ma.fields.Nested(ItemSchema))

        assert MarshmallowParser(repository="svc").parse(MySchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "MySchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "inventory",
                    "type": "object",
                    "is_required": False,
                    "is_nullable": False,
                    "unknown": "forbid",
                    "fields": [
                        {
                            "name": "count",
                            "type": "integer",
                            "is_required": False,
                            "is_nullable": False,
                        },
                    ],
                    "metadata": {"key_type": "string"},
                }
            ],
        }

    def test_enum_field_produces_same_contract_shape_as_one_of(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            color = ma.fields.Enum(_Color)

        assert MarshmallowParser(repository="svc").parse(MySchema).to_dict() == {
            "topic": "t",
            "role": "producer",
            "repository": "svc",
            "class_name": "MySchema",
            "unknown": "forbid",
            "fields": [
                {
                    "name": "color",
                    "type": "string",
                    "is_required": False,
                    "is_nullable": False,
                    "metadata": {"allowed_values": ["red", "green", "blue"]},
                }
            ],
        }

    def test_one_of_validator_appears_as_allowed_values_in_metadata(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            status = ma.fields.String(validate=mv.OneOf(["active", "inactive"]))

        field = MarshmallowParser(repository="svc").parse(MySchema).to_dict()["fields"][0]

        assert field == {
            "name": "status",
            "type": "string",
            "is_required": False,
            "is_nullable": False,
            "metadata": {"allowed_values": ["active", "inactive"]},
        }

    def test_and_validator_extracts_one_of_and_ignores_other_validators(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            status = ma.fields.String(
                validate=mv.And(mv.Length(min=1), mv.OneOf(["active", "inactive"]))
            )

        field = MarshmallowParser(repository="svc").parse(MySchema).to_dict()["fields"][0]

        assert field == {
            "name": "status",
            "type": "string",
            "is_required": False,
            "is_nullable": False,
            "metadata": {"allowed_values": ["active", "inactive"]},
        }

    def test_non_enum_validators_are_ignored(self) -> None:
        @contract(topic="t", role=Role.PRODUCER)
        class MySchema(ma.Schema):
            username = ma.fields.String(validate=mv.Length(min=1, max=10))
            score = ma.fields.Integer(validate=mv.Range(min=0, max=100))
            code = ma.fields.String(validate=mv.Regexp(r"^\d+$"))
            kind = ma.fields.String(validate=mv.Equal("active"))
            state = ma.fields.String(validate=mv.NoneOf(["deleted"]))
            colors = ma.fields.String(validate=mv.ContainsOnly(["red", "blue"]))

        fields = MarshmallowParser(repository="svc").parse(MySchema).to_dict()["fields"]

        assert all("metadata" not in field for field in fields)
