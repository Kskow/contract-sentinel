import json
from unittest.mock import MagicMock, patch

import pytest
from marshmallow import Schema, fields

from contract_sentinel.domain.errors import (
    InvalidContractError,
    NoContractsFoundError,
    SchemaParseError,
)
from contract_sentinel.domain.participant import Role, contract
from contract_sentinel.domain.report import ValidationReport, ValidationStatus
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.schema import ContractField, ContractSchema, FieldType
from contract_sentinel.factory import get_class_parser
from contract_sentinel.services.validate import (
    validate_local_contracts,
    validate_published_contracts,
)
from tests.helpers import InMemoryStore, create_schema


@contract(topic="orders", role=Role.PRODUCER)
class OrderSchema(Schema):
    id = fields.Integer()


@contract(topic="orders", role=Role.CONSUMER)
class OrderEventSchema(Schema):
    id = fields.Integer()


@contract(topic="payments", role=Role.CONSUMER)
class PaymentSchema(Schema):
    id = fields.Integer()


@contract(topic="orders", role=Role.PRODUCER)
class BrokenSchema:
    pass


def _published(
    role: Role,
    repository: str = "other-repo",
    topic: str = "orders",
    id_type: FieldType = FieldType.INTEGER,
) -> ContractSchema:
    id_field = ContractField(id_type)
    return create_schema({"id": id_field}, topic=topic, role=role, repository=repository)


def _store_with_old_format(schema: ContractSchema) -> InMemoryStore:
    store = InMemoryStore()
    store.files[schema.to_store_key()] = json.dumps({**schema.to_dict(), "format_version": 2})
    return store


def _validate_local(store: InMemoryStore, *classes: type) -> ValidationReport:
    parse = get_class_parser("test-repo")
    return validate_local_contracts(store, parse, list(classes), "test-repo")


def _pair_ids(report: ValidationReport) -> list[tuple[str, str | None, str | None]]:
    pair_ids = []
    for contract_report in report.contracts:
        for pair in contract_report.pairs:
            pair_ids.append((contract_report.topic, pair.producer_id, pair.consumer_id))
    return pair_ids


class TestValidateLocalContracts:
    def test_compares_a_local_schema_with_its_published_counterparts(self) -> None:
        store = InMemoryStore(
            _published(Role.CONSUMER),
            _published(Role.CONSUMER, topic="orders/created"),
            _published(Role.PRODUCER),
        )
        store.files["payments/producer/other-repo/OrderSchema.json"] = "{not json"
        store.files["README.txt"] = "not a contract"

        report = _validate_local(store, OrderSchema)

        assert _pair_ids(report) == [
            ("orders", "test-repo/OrderSchema", "other-repo/OrderSchema"),
        ]
        assert report.status is ValidationStatus.PASSED

    def test_fails_when_a_counterpart_is_incompatible(self) -> None:
        store = InMemoryStore(_published(Role.CONSUMER, id_type=FieldType.STRING))

        assert _validate_local(store, OrderSchema).status is ValidationStatus.FAILED

    def test_local_schemas_replace_what_the_repository_has_published(self) -> None:
        outdated = _published(Role.CONSUMER, repository="test-repo", id_type=FieldType.STRING)

        report = _validate_local(InMemoryStore(outdated), OrderSchema, OrderEventSchema)

        assert _pair_ids(report) == [
            ("orders", "test-repo/OrderSchema", "test-repo/OrderEventSchema"),
            ("orders", "test-repo/OrderSchema", "test-repo/OrderEventSchema"),
        ]
        assert report.status is ValidationStatus.PASSED

    def test_does_not_compare_local_schemas_of_different_topics(self) -> None:
        report = _validate_local(InMemoryStore(), OrderSchema, PaymentSchema)

        assert _pair_ids(report) == [
            ("orders", "test-repo/OrderSchema", None),
            ("payments", None, "test-repo/PaymentSchema"),
        ]

    def test_warns_about_a_counterpart_in_another_format(self) -> None:
        store = _store_with_old_format(_published(Role.CONSUMER))

        report = _validate_local(store, OrderSchema)

        assert _pair_ids(report) == [
            ("orders", "test-repo/OrderSchema", None),
            ("orders", None, "other-repo/OrderSchema"),
        ]
        assert report.contracts[0].pairs[1].violations[0].rule is RuleName.UNSUPPORTED_FORMAT
        assert report.status is ValidationStatus.PASSED

    def test_raises_when_there_are_no_classes(self) -> None:
        with pytest.raises(NoContractsFoundError, match="pass --allow-empty"):
            _validate_local(InMemoryStore())

    def test_raises_naming_the_class_that_cannot_be_parsed(self) -> None:
        with pytest.raises(SchemaParseError) as error:
            _validate_local(InMemoryStore(), BrokenSchema)

        assert str(error.value).startswith(
            f"Could not parse {__name__}.BrokenSchema: UnsupportedFrameworkError: "
        )


class TestValidatePublishedContracts:
    def test_compares_the_contracts_of_each_topic(self) -> None:
        store = InMemoryStore(
            _published(Role.PRODUCER, topic="payments"),
            _published(Role.PRODUCER),
            _published(Role.CONSUMER, id_type=FieldType.STRING),
        )
        store.files["README.txt"] = "not a contract"

        report = validate_published_contracts(store)

        assert _pair_ids(report) == [
            ("orders", "other-repo/OrderSchema", "other-repo/OrderSchema"),
            ("payments", "other-repo/OrderSchema", None),
        ]
        assert report.status is ValidationStatus.FAILED

    def test_warns_about_a_contract_in_another_format(self) -> None:
        store = _store_with_old_format(_published(Role.PRODUCER))

        report = validate_published_contracts(store)

        assert _pair_ids(report) == [("orders", "other-repo/OrderSchema", None)]
        assert report.status is ValidationStatus.PASSED

    @patch.object(InMemoryStore, "get_file", new=MagicMock(return_value=None))
    def test_skips_a_contract_deleted_after_it_was_listed(self) -> None:
        store = InMemoryStore(_published(Role.PRODUCER))

        assert validate_published_contracts(store) == ValidationReport([])

    def test_raises_naming_a_corrupt_contract(self) -> None:
        store = InMemoryStore()
        store.files["orders/producer/svc/OrderSchema.json"] = "{not json"

        with pytest.raises(InvalidContractError, match="orders/producer/svc/OrderSchema"):
            validate_published_contracts(store)
