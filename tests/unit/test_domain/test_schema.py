import pytest

from contract_sentinel.domain.errors import UnsupportedContractFormatError
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.schema import (
    ContractField,
    ContractSchema,
    UnknownFieldBehaviour,
)
from tests.unit.helpers import create_element, create_field, create_schema


class TestContractField:
    def test_round_trip_with_all_flags_set(self) -> None:
        field = ContractField(
            "string", is_required=True, is_nullable=True, allowed_values=["active", "inactive"]
        )

        expected = {
            "type": "string",
            "is_required": True,
            "is_nullable": True,
            "allowed_values": ["active", "inactive"],
        }
        assert field.to_dict() == expected
        assert ContractField.from_dict(expected) == field

    def test_to_dict_omits_false_flags_and_unset_keys(self) -> None:
        assert create_field("integer", is_required=False).to_dict() == {"type": "integer"}

    def test_array_items_and_map_values_serialise_without_name_or_required_flag(self) -> None:
        field = create_field(
            "object",
            values=create_element("array", items=create_element("integer", is_nullable=True)),
        )

        assert field.to_dict()["values"] == {
            "type": "array",
            "items": {"type": "integer", "is_nullable": True},
        }
        assert ContractField.from_dict(field.to_dict()) == field

    def test_fields_serialise_as_a_dict_keyed_by_wire_name_in_declaration_order(self) -> None:
        parent = create_field(
            "object",
            fields={"zip": create_field(), "city": create_field("string", is_required=False)},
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
        schema = create_schema({"id": create_field("integer")}, topic="orders.created")

        assert schema.to_dict() == {
            "format_version": 2,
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
                    "object",
                    fields={"street": create_field()},
                    unknown=UnknownFieldBehaviour.ALLOW,
                ),
            },
            role=Role.CONSUMER,
            unknown=UnknownFieldBehaviour.IGNORE,
        )

        assert ContractSchema.from_dict(schema.to_dict()) == schema

    def test_from_dict_rejects_another_format_version(self) -> None:
        data = {**create_schema().to_dict(), "format_version": 3}

        with pytest.raises(UnsupportedContractFormatError) as exc_info:
            ContractSchema.from_dict(data)

        assert str(exc_info.value) == (
            "Contract orders/producer/test-repo/OrderSchema uses format version 3,"
            " but this version of contract-sentinel reads version 2."
            " Republish it with `sentinel publish-contracts`."
        )

    @pytest.mark.parametrize(
        ("topic", "role", "repository", "class_name", "expected_key"),
        [
            (
                "orders.created",
                Role.PRODUCER,
                "order-service",
                "OrderSchema",
                "orders.created/producer/order-service/OrderSchema.json",
            ),
            (
                "orders.created",
                Role.CONSUMER,
                "billing-service",
                "InvoiceSchema",
                "orders.created/consumer/billing-service/InvoiceSchema.json",
            ),
            (
                "orders/created",
                Role.PRODUCER,
                "order-service",
                "OrderSchema",
                "orders/created/producer/order-service/OrderSchema.json",
            ),
        ],
    )
    def test_to_store_key_builds_topic_role_repository_class_path(
        self, topic: str, role: Role, repository: str, class_name: str, expected_key: str
    ) -> None:
        schema = create_schema(topic=topic, role=role, repository=repository, class_name=class_name)

        assert schema.to_store_key() == expected_key
