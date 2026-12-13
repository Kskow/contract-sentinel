from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

import pytest

from contract_sentinel.domain.errors import (
    InvalidContractError,
    NoContractsFoundError,
    SchemaParseError,
)
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.report import ValidationStatus
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.schema import FieldType
from contract_sentinel.services.validate import (
    validate_local_contracts,
    validate_published_contracts,
)
from tests.helpers import InMemoryStore, create_field, create_schema

if TYPE_CHECKING:
    from contract_sentinel.domain.report import ValidationReport
    from contract_sentinel.domain.schema import ContractSchema


class _FirstLocalClass:
    pass


class _SecondLocalClass:
    pass


_LOCAL_CLASSES: list[type] = [_FirstLocalClass, _SecondLocalClass]


def _validate_local(
    store: InMemoryStore, *local_schemas: ContractSchema, allow_empty: bool = False
) -> ValidationReport:
    classes = _LOCAL_CLASSES[: len(local_schemas)]
    by_class = dict(zip(classes, local_schemas, strict=True))
    return validate_local_contracts(
        store, by_class.__getitem__, lambda: classes, "test-repo", allow_empty=allow_empty
    )


def _seed_old_format(store: InMemoryStore, schema: ContractSchema) -> None:
    store.files[schema.to_store_key()] = json.dumps({**schema.to_dict(), "format_version": 1})


def _pairs(report: ValidationReport) -> list[tuple[str, str | None, str | None]]:
    rows: list[tuple[str, str | None, str | None]] = []
    for contract in report.contracts:
        rows += [(contract.topic, pair.producer_id, pair.consumer_id) for pair in contract.pairs]
    return rows


_PRODUCER_ID = "producer-repo/OrderSchema"
_CONSUMER_ID = "consumer-repo/OrderSchema"


def _producer(topic: str = "orders", repository: str = "producer-repo") -> ContractSchema:
    return create_schema(
        {"id": create_field(FieldType.STRING)},
        topic=topic,
        role=Role.PRODUCER,
        repository=repository,
    )


def _consumer(
    topic: str = "orders", repository: str = "consumer-repo", id_type: FieldType = FieldType.STRING
) -> ContractSchema:
    return create_schema(
        {"id": create_field(id_type)}, topic=topic, role=Role.CONSUMER, repository=repository
    )


class TestValidateLocalContracts:
    def test_raises_when_there_are_no_local_classes(self) -> None:
        with pytest.raises(NoContractsFoundError, match="pass --allow-empty"):
            _validate_local(InMemoryStore(_producer()))

    def test_returns_an_empty_report_when_no_local_classes_are_allowed(self) -> None:
        assert _validate_local(InMemoryStore(_producer()), allow_empty=True).contracts == []

    def test_pairs_a_local_producer_with_published_consumers_only(self) -> None:
        store = InMemoryStore(_consumer(), _producer(repository="other-producer-repo"))

        report = _validate_local(store, _producer())

        assert _pairs(report) == [("orders", _PRODUCER_ID, _CONSUMER_ID)]

    def test_pairs_a_local_consumer_with_published_producers_only(self) -> None:
        store = InMemoryStore(_producer(), _consumer(repository="other-consumer-repo"))

        report = _validate_local(store, _consumer())

        assert _pairs(report) == [("orders", _PRODUCER_ID, _CONSUMER_ID)]

    def test_reports_each_local_schema_on_its_own_topic(self) -> None:
        store = InMemoryStore(_consumer("orders"), _consumer("orders/created"))

        report = _validate_local(store, _producer("orders/created"), _producer("payments"))

        assert _pairs(report) == [
            ("orders/created", _PRODUCER_ID, _CONSUMER_ID),
            ("payments", _PRODUCER_ID, None),
        ]

    def test_ignores_counterparts_published_on_a_nested_topic(self) -> None:
        store = InMemoryStore(_consumer("orders"), _consumer("orders/created", "nested-repo"))

        report = _validate_local(store, _producer("orders"))

        assert _pairs(report) == [("orders", _PRODUCER_ID, _CONSUMER_ID)]

    def test_fails_when_a_published_counterpart_is_incompatible(self) -> None:
        report = _validate_local(InMemoryStore(_consumer(id_type=FieldType.INTEGER)), _producer())

        assert report.status == ValidationStatus.FAILED

    def test_pairs_local_schemas_with_each_other_instead_of_their_published_copies(self) -> None:
        # Published: the repository's old consumer, which the local change made compatible.
        stale_consumer = _consumer(repository="test-repo", id_type=FieldType.INTEGER)
        local_producer = _producer(repository="test-repo")
        local_consumer = _consumer(repository="test-repo")

        report = _validate_local(InMemoryStore(stale_consumer), local_producer, local_consumer)

        assert _pairs(report) == [
            ("orders", "test-repo/OrderSchema", "test-repo/OrderSchema"),
            ("orders", "test-repo/OrderSchema", "test-repo/OrderSchema"),
        ]
        assert report.status == ValidationStatus.PASSED

    def test_raises_a_schema_parse_error_naming_the_class(self) -> None:
        def parse(cls: type) -> ContractSchema:
            raise TypeError("__init__() missing 1 required positional argument: 'ctx'")

        with pytest.raises(SchemaParseError) as exc_info:
            validate_local_contracts(
                InMemoryStore(), parse, lambda: [_FirstLocalClass], "test-repo"
            )

        assert str(exc_info.value) == (
            f"Could not parse {__name__}._FirstLocalClass: TypeError:"
            " __init__() missing 1 required positional argument: 'ctx'"
        )

    def test_warns_about_a_counterpart_in_an_unreadable_format_and_skips_it(self) -> None:
        store = InMemoryStore()
        _seed_old_format(store, _consumer())

        report = _validate_local(store, _producer())

        [contract] = report.contracts
        assert [(pair.producer_id, pair.consumer_id) for pair in contract.pairs] == [
            (_PRODUCER_ID, None),
            (None, _CONSUMER_ID),
        ]
        assert contract.pairs[1].violations[0].rule == RuleName.UNSUPPORTED_FORMAT
        assert report.status == ValidationStatus.PASSED


class TestValidatePublishedContracts:
    def test_returns_an_empty_report_when_the_store_is_empty(self) -> None:
        assert validate_published_contracts(InMemoryStore()).contracts == []

    def test_groups_published_contracts_by_topic(self) -> None:
        store = InMemoryStore(
            _producer("orders"),
            _consumer("orders"),
            _producer("orders/created"),
            _consumer("orders/created"),
        )

        report = validate_published_contracts(store)

        assert _pairs(report) == [
            ("orders", _PRODUCER_ID, _CONSUMER_ID),
            ("orders/created", _PRODUCER_ID, _CONSUMER_ID),
        ]

    def test_ignores_objects_that_are_not_contracts(self) -> None:
        store = InMemoryStore(_producer(), _consumer())
        store.files["README.txt"] = "not a contract"

        assert _pairs(validate_published_contracts(store)) == [
            ("orders", _PRODUCER_ID, _CONSUMER_ID)
        ]

    def test_raises_an_invalid_contract_error_naming_a_corrupt_contract(self) -> None:
        key = "orders/producer/svc/OrderSchema.json"
        store = InMemoryStore()
        store.files[key] = "{not json"

        with pytest.raises(InvalidContractError, match=re.escape(key)):
            validate_published_contracts(store)

    def test_warns_about_a_contract_in_an_unreadable_format_and_validates_the_rest(
        self,
    ) -> None:
        store = InMemoryStore(_producer(), _consumer(id_type=FieldType.INTEGER))
        _seed_old_format(store, _consumer(topic="payments"))

        report = validate_published_contracts(store)

        assert _pairs(report) == [
            ("orders", _PRODUCER_ID, _CONSUMER_ID),
            ("payments", None, _CONSUMER_ID),
        ]
        assert report.contracts[1].pairs[0].violations[0].rule == RuleName.UNSUPPORTED_FORMAT
        assert report.status == ValidationStatus.FAILED

    def test_fails_when_published_contracts_are_incompatible(self) -> None:
        report = validate_published_contracts(
            InMemoryStore(_producer(), _consumer(id_type=FieldType.INTEGER))
        )

        assert report.status == ValidationStatus.FAILED
