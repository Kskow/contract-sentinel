import pytest

from contract_sentinel.domain.errors import UnsupportedContractFormatError
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.schema import (
    ContractField,
    ContractKey,
    ContractSchema,
    FieldType,
    TemporalFormat,
    TemporalKind,
    Timezone,
    UnknownFieldBehaviour,
)
from tests.helpers import create_element, create_field, create_schema


class TestContractField:
    def test_round_trip_with_all_flags_set(self) -> None:
        field = ContractField(
            FieldType.STRING,
            is_required=True,
            is_nullable=True,
            allowed_values=["active", "inactive"],
        )

        expected = {
            "type": "string",
            "is_required": True,
            "is_nullable": True,
            "allowed_values": ["active", "inactive"],
        }
        assert field.to_dict() == expected
        assert ContractField.from_dict(expected) == field

    def test_round_trip_with_a_temporal_format(self) -> None:
        field = create_field(
            temporal=TemporalFormat(TemporalKind.DATETIME, "%d/%m/%Y", Timezone.AWARE)
        )
        without_timezone = create_field(temporal=TemporalFormat(TemporalKind.DATE, "iso"))

        expected = {
            "type": "string",
            "is_required": True,
            "temporal": {"kind": "datetime", "format": "%d/%m/%Y", "timezone": "aware"},
        }
        assert field.to_dict() == expected
        assert ContractField.from_dict(expected) == field
        assert without_timezone.to_dict()["temporal"] == {"kind": "date", "format": "iso"}
        assert ContractField.from_dict(without_timezone.to_dict()) == without_timezone

    def test_to_dict_omits_false_flags_and_unset_keys(self) -> None:
        assert create_field(FieldType.INTEGER, is_required=False).to_dict() == {"type": "integer"}

    def test_array_items_and_map_values_serialise_without_name_or_required_flag(self) -> None:
        field = create_field(
            FieldType.OBJECT,
            values=create_element(
                FieldType.ARRAY, items=create_element(FieldType.INTEGER, is_nullable=True)
            ),
        )

        assert field.to_dict()["values"] == {
            "type": "array",
            "items": {"type": "integer", "is_nullable": True},
        }
        assert ContractField.from_dict(field.to_dict()) == field

    def test_fields_serialise_as_a_dict_keyed_by_wire_name_in_declaration_order(self) -> None:
        parent = create_field(
            FieldType.OBJECT,
            fields={
                "zip": create_field(),
                "city": create_field(FieldType.STRING, is_required=False),
            },
            unknown=UnknownFieldBehaviour.ALLOW,
        )

        serialised = parent.to_dict()

        assert serialised == {
            "type": "object",
            "is_required": True,
            "fields": {"zip": {"type": "string", "is_required": True}, "city": {"type": "string"}},
            "unknown": "allow",
        }
        assert list(serialised["fields"]) == ["zip", "city"]
        assert ContractField.from_dict(serialised) == parent

    def test_from_dict_keeps_an_empty_fields_dict_as_a_fixed_schema_object(self) -> None:
        field = ContractField.from_dict({"type": "object", "fields": {}})

        assert field.fields == {}


class TestContractSchema:
    def test_to_dict_wraps_the_payload_and_writes_the_format_version(self) -> None:
        schema = create_schema({"id": create_field(FieldType.INTEGER)}, topic="orders.created")

        assert schema.to_dict() == {
            "format_version": 1,
            "topic": "orders.created",
            "role": "producer",
            "repository": "test-repo",
            "class_name": "OrderSchema",
            "payload": {
                "type": "object",
                "fields": {"id": {"type": "integer", "is_required": True}},
                "unknown": "forbid",
            },
        }

    def test_round_trip_preserves_equality(self) -> None:
        schema = create_schema(
            {
                "name": create_field(),
                "address": create_field(
                    FieldType.OBJECT,
                    fields={"street": create_field()},
                    unknown=UnknownFieldBehaviour.ALLOW,
                ),
            },
            role=Role.CONSUMER,
            unknown=UnknownFieldBehaviour.IGNORE,
        )

        assert ContractSchema.from_dict(schema.to_dict()) == schema

    def test_from_dict_rejects_an_unreadable_format_version(self) -> None:
        data = {**create_schema().to_dict(), "format_version": 2}

        with pytest.raises(UnsupportedContractFormatError) as exc_info:
            ContractSchema.from_dict(data)

        assert str(exc_info.value) == (
            "Contract orders/producer/test-repo/OrderSchema uses format version 2,"
            " but this version of contract-sentinel reads only version 1."
            " Republish it with `sentinel publish-contracts`."
        )

    @pytest.mark.parametrize(
        ("topic", "role", "expected_key"),
        [
            ("orders.created", Role.PRODUCER, "orders.created/producer/svc/OrderSchema.json"),
            ("orders.created", Role.CONSUMER, "orders.created/consumer/svc/OrderSchema.json"),
            ("orders/created", Role.PRODUCER, "orders/created/producer/svc/OrderSchema.json"),
        ],
    )
    def test_to_store_key_builds_topic_role_repository_class_path(
        self, topic: str, role: Role, expected_key: str
    ) -> None:
        schema = create_schema(topic=topic, role=role, repository="svc")

        assert schema.to_store_key() == expected_key


class TestContractKey:
    @pytest.mark.parametrize(
        ("key", "expected"),
        [
            (
                "orders/producer/svc/OrderSchema.json",
                ContractKey("orders", Role.PRODUCER, "svc", "OrderSchema"),
            ),
            (
                "orders/created/consumer/svc/OrderSchema.json",
                ContractKey("orders/created", Role.CONSUMER, "svc", "OrderSchema"),
            ),
        ],
    )
    def test_parse_splits_a_contract_key(self, key: str, expected: ContractKey) -> None:
        assert ContractKey.parse(key) == expected
        assert str(expected) == key

    @pytest.mark.parametrize(
        "key",
        [
            "readme.txt",
            "producer/svc/OrderSchema.json",
            "orders/producer/svc/OrderSchema.txt",
            "orders/publisher/svc/OrderSchema.json",
            "orders/producer//OrderSchema.json",
            "orders/producer/svc/.json",
        ],
    )
    def test_parse_returns_none_for_a_key_that_is_not_a_contract(self, key: str) -> None:
        assert ContractKey.parse(key) is None
