import pytest

from contract_warden.domain.errors import UnsupportedContractFormatError
from contract_warden.domain.participant import Role
from contract_warden.domain.schema import (
    ContractField,
    ContractKey,
    ContractSchema,
    FieldType,
    TemporalFormat,
    TemporalKind,
    Timezone,
    UnknownFieldBehaviour,
)
from tests.helpers import create_schema


class TestContractField:
    def test_leaves_out_everything_that_is_not_set(self) -> None:
        field = ContractField(FieldType.OBJECT, fields={"id": ContractField(FieldType.INTEGER)})

        assert field.to_dict() == {"type": "object", "fields": {"id": {"type": "integer"}}}

    def test_writes_and_reads_every_attribute(self) -> None:
        created_at = TemporalFormat(TemporalKind.DATETIME, "iso", Timezone.AWARE)
        birthday = TemporalFormat(TemporalKind.DATE, "iso")
        field = ContractField(
            FieldType.OBJECT,
            is_required=True,
            is_nullable=True,
            fields={
                "status": ContractField(FieldType.STRING, allowed_values=["on", False]),
                "tags": ContractField(FieldType.ARRAY, items=ContractField(FieldType.STRING)),
                "scores": ContractField(FieldType.OBJECT, values=ContractField(FieldType.NUMBER)),
                "created_at": ContractField(FieldType.STRING, temporal=created_at),
                "birthday": ContractField(FieldType.STRING, temporal=birthday),
                "price": ContractField(FieldType.STRING, numeric_type=FieldType.NUMBER),
            },
            unknown=UnknownFieldBehaviour.IGNORE,
        )
        data = {
            "type": "object",
            "is_required": True,
            "is_nullable": True,
            "fields": {
                "status": {"type": "string", "allowed_values": ["on", False]},
                "tags": {"type": "array", "items": {"type": "string"}},
                "scores": {"type": "object", "values": {"type": "number"}},
                "created_at": {
                    "type": "string",
                    "temporal": {"kind": "datetime", "format": "iso", "timezone": "aware"},
                },
                "birthday": {
                    "type": "string",
                    "temporal": {"kind": "date", "format": "iso"},
                },
                "price": {"type": "string", "numeric_type": "number"},
            },
            "unknown": "ignore",
        }

        assert field.to_dict() == data
        assert ContractField.from_dict(data) == field

    def test_an_object_without_properties_is_not_an_open_map(self) -> None:
        field = ContractField(FieldType.OBJECT, fields={})

        assert ContractField.from_dict(field.to_dict()) == field


class TestContractSchema:
    def test_writes_and_reads_the_contract_with_its_format_version(self) -> None:
        schema = create_schema(message_type="OrderCreated")
        data = {
            "format_version": 1,
            "topic": "orders",
            "message_type": "OrderCreated",
            "role": "producer",
            "repository": "test-repo",
            "class_name": "OrderSchema",
            "payload": {"type": "object", "fields": {}, "unknown": "forbid"},
        }

        assert schema.to_dict() == data
        assert ContractSchema.from_dict(data) == schema

    def test_rejects_another_format_version(self) -> None:
        data = {**create_schema().to_dict(), "format_version": 2}

        with pytest.raises(UnsupportedContractFormatError) as error:
            ContractSchema.from_dict(data)

        assert str(error.value) == (
            "Contract orders/producer/test-repo/OrderSchema uses format version 2,"
            " but this version of contract-warden reads only version 1."
            " Republish it with `contract-warden publish-contracts`."
        )


class TestIsCounterpartOf:
    @pytest.mark.parametrize(
        ("producer_type", "consumer_type", "expected"),
        [
            (None, None, True),
            ("OrderCreated", None, True),
            (None, "OrderCreated", True),
            ("OrderCreated", "OrderCreated", True),
            ("OrderCreated", "OrderCancelled", False),
        ],
    )
    def test_matches_the_same_message_type_or_none(
        self, producer_type: str | None, consumer_type: str | None, expected: bool
    ) -> None:
        producer = create_schema(message_type=producer_type)
        consumer = create_schema(message_type=consumer_type, role=Role.CONSUMER)

        assert producer.is_counterpart_of(consumer) is expected

    def test_does_not_match_the_same_role(self) -> None:
        assert not create_schema().is_counterpart_of(create_schema(repository="other-repo"))

    def test_does_not_match_another_topic(self) -> None:
        consumer = create_schema(topic="payments", role=Role.CONSUMER)

        assert not create_schema().is_counterpart_of(consumer)


class TestContractKey:
    def test_a_topic_may_contain_slashes(self) -> None:
        schema = create_schema(topic="orders/created", role=Role.CONSUMER, repository="svc")

        key = schema.to_store_key()

        assert key == "orders/created/consumer/svc/OrderSchema.json"
        assert ContractKey.parse(key) == ContractKey(
            "orders/created", Role.CONSUMER, "svc", "OrderSchema"
        )

    @pytest.mark.parametrize(
        "key",
        [
            "producer/svc/OrderSchema.json",
            "orders/producer/svc/OrderSchema.txt",
            "orders/publisher/svc/OrderSchema.json",
            "orders/producer/svc/.json",
        ],
    )
    def test_rejects_a_key_that_is_not_a_contract(self, key: str) -> None:
        assert ContractKey.parse(key) is None
