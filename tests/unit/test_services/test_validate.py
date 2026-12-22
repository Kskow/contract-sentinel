import json
from unittest.mock import MagicMock, patch

import pytest
from marshmallow import Schema, fields

from contract_warden.domain.errors import (
    InvalidContractError,
    NoContractsFoundError,
    SchemaParseError,
)
from contract_warden.domain.participant import Role, contract
from contract_warden.domain.report import ValidationReport, ValidationStatus
from contract_warden.domain.rules.violation import RuleName
from contract_warden.domain.schema import ContractField, ContractSchema, FieldType
from contract_warden.factory import get_class_parser
from contract_warden.services.validate import validate_contracts
from tests.helpers import InMemoryStore, create_schema


@contract(topic="orders", role=Role.PRODUCER)
class OrderSchema(Schema):
    id = fields.Integer()


@contract(topic="orders", role=Role.CONSUMER)
class OrderEventSchema(Schema):
    id = fields.Integer()


@contract(topic="orders", message_type="OrderCreated", role=Role.PRODUCER)
class OrderCreatedSchema(Schema):
    id = fields.Integer()


@contract(topic="orders", message_type="OrderCancelled", role=Role.PRODUCER)
class OrderCancelledSchema(Schema):
    id = fields.String()


@contract(topic="payments", role=Role.CONSUMER)
class PaymentSchema(Schema):
    id = fields.Integer()


@contract(topic="orders", role=Role.PRODUCER)
class BrokenSchema:
    pass


def _published(
    role: Role,
    repository: str = "other-repo",
    id_type: FieldType = FieldType.INTEGER,
    message_type: str | None = None,
) -> ContractSchema:
    fields = {"id": ContractField(id_type)}
    return create_schema(fields, role=role, repository=repository, message_type=message_type)


def _store_with_old_format(schema: ContractSchema) -> InMemoryStore:
    store = InMemoryStore()
    store.files[schema.to_store_key()] = json.dumps({**schema.to_dict(), "format_version": 2})
    return store


def _validate(store: InMemoryStore, *classes: type) -> ValidationReport:
    parse = get_class_parser("test-repo")
    return validate_contracts(store, parse, list(classes), "test-repo")


def _pair_ids(report: ValidationReport) -> list[tuple[str, str | None, str | None]]:
    pair_ids = []
    for contract_report in report.contracts:
        for pair in contract_report.pairs:
            pair_ids.append((contract_report.topic, pair.producer_id, pair.consumer_id))
    return pair_ids


class TestValidateContracts:
    def test_compares_a_local_schema_with_its_published_counterparts(self) -> None:
        store = InMemoryStore(
            _published(Role.CONSUMER),
            create_schema(topic="orders/created", role=Role.CONSUMER, repository="other-repo"),
            _published(Role.PRODUCER),
        )
        store.files["payments/producer/other-repo/OrderSchema.json"] = "{not json"
        store.files["README.txt"] = "not a contract"

        report = _validate(store, OrderSchema)

        assert _pair_ids(report) == [("orders", "test-repo/OrderSchema", "other-repo/OrderSchema")]
        assert report.status is ValidationStatus.PASSED

    def test_fails_when_a_counterpart_is_incompatible(self) -> None:
        store = InMemoryStore(_published(Role.CONSUMER, id_type=FieldType.STRING))

        assert _validate(store, OrderSchema).status is ValidationStatus.FAILED

    def test_local_schemas_replace_what_the_repository_has_published(self) -> None:
        outdated = _published(Role.CONSUMER, repository="test-repo", id_type=FieldType.STRING)

        report = _validate(InMemoryStore(outdated), OrderSchema, OrderEventSchema)

        assert _pair_ids(report) == [
            ("orders", "test-repo/OrderSchema", "test-repo/OrderEventSchema")
        ]
        assert report.status is ValidationStatus.PASSED

    def test_does_not_compare_local_schemas_of_different_topics(self) -> None:
        report = _validate(InMemoryStore(), OrderSchema, PaymentSchema)

        assert _pair_ids(report) == [
            ("orders", "test-repo/OrderSchema", None),
            ("payments", None, "test-repo/PaymentSchema"),
        ]

    def test_reports_all_message_types_of_a_topic_together(self) -> None:
        store = InMemoryStore(_published(Role.CONSUMER, message_type="OrderCreated"))

        report = _validate(store, OrderCreatedSchema, OrderCancelledSchema)

        assert [contract_report.topic for contract_report in report.contracts] == ["orders"]
        assert _pair_ids(report) == [
            ("orders", "test-repo/OrderCreatedSchema", "other-repo/OrderSchema"),
            ("orders", "test-repo/OrderCancelledSchema", None),
        ]
        assert report.status is ValidationStatus.PASSED

    def test_warns_about_a_counterpart_in_another_format(self) -> None:
        store = _store_with_old_format(_published(Role.CONSUMER))

        report = _validate(store, OrderSchema)

        assert _pair_ids(report) == [
            ("orders", "test-repo/OrderSchema", None),
            ("orders", None, "other-repo/OrderSchema"),
        ]
        assert report.contracts[0].pairs[1].violations[0].rule is RuleName.UNSUPPORTED_FORMAT
        assert report.status is ValidationStatus.PASSED

    def test_warns_about_a_producer_in_another_format(self) -> None:
        report = _validate(_store_with_old_format(_published(Role.PRODUCER)), OrderEventSchema)

        assert _pair_ids(report) == [
            ("orders", None, "test-repo/OrderEventSchema"),
            ("orders", "other-repo/OrderSchema", None),
        ]

    def test_raises_when_there_are_no_classes(self) -> None:
        with pytest.raises(NoContractsFoundError, match="pass --allow-empty"):
            _validate(InMemoryStore())

    def test_raises_naming_the_class_that_cannot_be_parsed(self) -> None:
        with pytest.raises(SchemaParseError) as error:
            _validate(InMemoryStore(), BrokenSchema)

        assert str(error.value).startswith(
            f"Could not parse {__name__}.BrokenSchema: UnsupportedFrameworkError: "
        )

    def test_raises_naming_a_corrupt_contract(self) -> None:
        store = InMemoryStore()
        store.files["orders/consumer/svc/OrderSchema.json"] = "{not json"

        with pytest.raises(InvalidContractError, match="orders/consumer/svc/OrderSchema"):
            _validate(store, OrderSchema)

    @patch.object(InMemoryStore, "get_file", new=MagicMock(return_value=None))
    def test_skips_a_contract_deleted_after_it_was_listed(self) -> None:
        store = InMemoryStore(_published(Role.CONSUMER))

        report = _validate(store, OrderSchema)

        assert _pair_ids(report) == [("orders", "test-repo/OrderSchema", None)]
