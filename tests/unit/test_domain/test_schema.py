from contract_sentinel.domain.schema import (
    MAP_VALUE_NAME,
    ContractField,
    ContractSchema,
    UnknownFieldBehaviour,
)
from tests.unit.helpers import create_element, create_field


class TestContractField:
    def test_init_stores_all_fields_correctly(self) -> None:
        field = ContractField(
            name="status",
            type="string",
            is_required=True,
            is_nullable=False,
            allowed_values=["active", "inactive"],
        )

        expected = {
            "name": "status",
            "type": "string",
            "is_required": True,
            "is_nullable": False,
            "allowed_values": ["active", "inactive"],
        }
        assert field.to_dict() == expected
        assert ContractField.from_dict(expected) == field

    def test_round_trip_with_array_items_and_map_values(self) -> None:
        map_value = ContractField(
            name=MAP_VALUE_NAME,
            type="array",
            is_required=False,
            is_nullable=False,
            items=create_element("integer", is_nullable=True),
        )
        field = create_field("scores", "object", values=map_value)

        assert field.to_dict()["values"] == {
            "name": "{}",
            "type": "array",
            "is_required": False,
            "is_nullable": False,
            "items": {"name": "[]", "type": "integer", "is_required": False, "is_nullable": True},
        }
        assert ContractField.from_dict(field.to_dict()) == field

    def test_from_dict_ignores_metadata_written_by_older_versions(self) -> None:
        data = {
            "name": "tags",
            "type": "array",
            "is_required": False,
            "is_nullable": False,
            "metadata": {"item_type": "string"},
        }

        assert ContractField.from_dict(data) == create_field("tags", "array", is_required=False)

    def test_to_dict_omits_optional_keys_when_unset(self) -> None:
        field = create_field("age", "integer", is_required=False)

        assert field.to_dict() == {
            "name": "age",
            "type": "integer",
            "is_required": False,
            "is_nullable": False,
        }

    def test_from_dict_ignores_flags_written_by_older_versions(self) -> None:
        data = {
            "name": "status",
            "type": "string",
            "is_required": False,
            "is_nullable": False,
            "has_default": True,
            "is_dump_only": True,
        }

        field = ContractField.from_dict(data)

        assert field == create_field("status", is_required=False)

    def test_to_dict_serialises_nested_fields_recursively(self) -> None:
        child = create_field("street")
        parent = create_field("address", "object", fields=[child])

        assert parent.to_dict()["fields"] == [child.to_dict()]

    def test_from_dict_round_trip_with_nested_fields(self) -> None:
        child = create_field("street")
        parent = create_field("address", "object", fields=[child])

        assert ContractField.from_dict(parent.to_dict()) == parent


class TestContractSchema:
    def test_round_trip_preserves_equality_with_empty_fields(self) -> None:
        schema = ContractSchema(
            topic="orders.created",
            role="producer",
            repository="my-service",
            class_name="OrderSchema",
            unknown=UnknownFieldBehaviour.FORBID,
            fields=[],
        )

        assert ContractSchema.from_dict(schema.to_dict()) == schema

    def test_round_trip_preserves_equality_with_multiple_fields(self) -> None:
        nested = ContractField(name="street", type="str", is_required=True, is_nullable=False)
        address = ContractField(
            name="address",
            type="object",
            is_required=True,
            is_nullable=False,
            fields=[nested],
            unknown=UnknownFieldBehaviour.ALLOW,
        )
        name_field = ContractField(
            name="name",
            type="str",
            is_required=True,
            is_nullable=False,
        )
        schema = ContractSchema(
            topic="users.registered",
            role="consumer",
            repository="user-service",
            class_name="UserSchema",
            unknown=UnknownFieldBehaviour.IGNORE,
            fields=[name_field, address],
        )

        assert ContractSchema.from_dict(schema.to_dict()) == schema

    def test_to_dict_serialises_unknown_as_string_literal(self) -> None:
        schema = ContractSchema(
            topic="orders.created",
            role="producer",
            repository="my-service",
            class_name="OrderSchema",
            unknown=UnknownFieldBehaviour.FORBID,
            fields=[],
        )

        assert schema.to_dict()["unknown"] == "forbid"

    def test_from_dict_deserialises_unknown_as_enum_member(self) -> None:
        data = {
            "topic": "orders.created",
            "role": "producer",
            "repository": "my-service",
            "class_name": "OrderSchema",
            "unknown": "allow",
            "fields": [],
        }

        assert ContractSchema.from_dict(data).unknown == UnknownFieldBehaviour.ALLOW

    def test_to_store_key_returns_producer_path(self) -> None:
        schema = ContractSchema(
            topic="orders.created",
            role="producer",
            repository="order-service",
            class_name="OrderSchema",
            unknown=UnknownFieldBehaviour.FORBID,
            fields=[],
        )

        assert schema.to_store_key() == "orders.created/producer/order-service/OrderSchema.json"

    def test_to_store_key_returns_consumer_path(self) -> None:
        schema = ContractSchema(
            topic="orders.created",
            role="consumer",
            repository="billing-service",
            class_name="InvoiceSchema",
            unknown=UnknownFieldBehaviour.IGNORE,
            fields=[],
        )

        assert schema.to_store_key() == "orders.created/consumer/billing-service/InvoiceSchema.json"

    def test_to_store_key_handles_topic_containing_slashes(self) -> None:
        schema = ContractSchema(
            topic="orders/created",
            role="producer",
            repository="order-service",
            class_name="OrderSchema",
            unknown=UnknownFieldBehaviour.FORBID,
            fields=[],
        )

        key = schema.to_store_key()

        assert key == "orders/created/producer/order-service/OrderSchema.json"

    def test_to_dict_serialises_all_root_fields_correctly(self) -> None:
        schema = ContractSchema(
            topic="orders.created",
            role="producer",
            repository="my-service",
            class_name="OrderSchema",
            unknown=UnknownFieldBehaviour.FORBID,
            fields=[],
        )

        assert schema.to_dict() == {
            "topic": "orders.created",
            "role": "producer",
            "repository": "my-service",
            "class_name": "OrderSchema",
            "unknown": "forbid",
            "fields": [],
        }
