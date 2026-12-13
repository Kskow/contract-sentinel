from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from contract_sentinel.domain.errors import NoContractsFoundError
from contract_sentinel.domain.schema import FieldType
from contract_sentinel.services.publish import (
    FailedOperation,
    OperationKind,
    PublishReport,
    publish_contracts,
)
from tests.helpers import InMemoryStore, create_field, create_schema

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractSchema


class _First:
    pass


class _Second:
    pass


_CLASSES = [_First, _Second]


def _publish(
    store: InMemoryStore, *results: ContractSchema | Exception, allow_empty: bool = False
) -> PublishReport:
    """Publish one class per result: the schema it parses to, or the error parsing raises."""
    classes = _CLASSES[: len(results)]
    by_class = dict(zip(classes, results, strict=True))

    def parse(cls: type) -> ContractSchema:
        if isinstance(result := by_class[cls], Exception):
            raise result
        return result

    return publish_contracts(store, parse, lambda: classes, "test-repo", allow_empty=allow_empty)


def _report(
    *,
    published: list[str] | None = None,
    updated: list[str] | None = None,
    unchanged: list[str] | None = None,
    pruned: list[str] | None = None,
    failed: list[FailedOperation] | None = None,
) -> PublishReport:
    return PublishReport(
        published=published or [],
        updated=updated or [],
        unchanged=unchanged or [],
        pruned=pruned or [],
        failed=failed or [],
    )


def _stored(store: InMemoryStore, schema: ContractSchema) -> dict[str, object] | None:
    content = store.get_file(schema.to_store_key())
    return json.loads(content) if content is not None else None


class TestPublishContracts:
    def test_publishes_a_new_contract(self) -> None:
        schema = create_schema()
        store = InMemoryStore()

        assert _publish(store, schema) == _report(published=[schema.to_store_key()])
        assert _stored(store, schema) == schema.to_dict()

    def test_skips_a_contract_whose_stored_content_is_identical(self) -> None:
        schema = create_schema()
        store = InMemoryStore()
        _publish(store, schema)

        assert _publish(store, schema) == _report(unchanged=[schema.to_store_key()])

    def test_rewrites_a_contract_whose_content_changed(self) -> None:
        stored = create_schema({"id": create_field(FieldType.INTEGER)})
        current = create_schema({"id": create_field(FieldType.STRING)})
        store = InMemoryStore(stored)

        assert _publish(store, current) == _report(updated=[current.to_store_key()])
        assert _stored(store, current) == current.to_dict()

    def test_reports_each_contract_under_its_own_outcome(self) -> None:
        new = create_schema(topic="orders")
        unchanged = create_schema(topic="payments")
        store = InMemoryStore()
        _publish(store, unchanged)

        assert _publish(store, new, unchanged) == _report(
            published=[new.to_store_key()], unchanged=[unchanged.to_store_key()]
        )


class TestPublishContractsParsePhase:
    def test_raises_and_changes_nothing_when_no_classes_are_found(self) -> None:
        store = InMemoryStore(create_schema())

        with pytest.raises(NoContractsFoundError, match="pass --allow-empty"):
            _publish(store)

        assert list(store.files) == [create_schema().to_store_key()]

    def test_prunes_every_contract_of_the_repository_when_empty_is_allowed(self) -> None:
        own = create_schema()
        other = create_schema(repository="other-repo")
        store = InMemoryStore(own, other)

        assert _publish(store, allow_empty=True) == _report(pruned=[own.to_store_key()])
        assert list(store.files) == [other.to_store_key()]

    def test_collects_every_parse_error_and_writes_nothing(self) -> None:
        store = InMemoryStore()

        report = _publish(store, ValueError("unsupported field"), ValueError("broken schema"))

        assert report == _report(
            failed=[
                FailedOperation(OperationKind.PUBLISH, "_First", "unsupported field"),
                FailedOperation(OperationKind.PUBLISH, "_Second", "broken schema"),
            ]
        )
        assert store.files == {}

    def test_a_parse_error_also_skips_pruning(self) -> None:
        stale = create_schema(class_name="OldSchema")
        store = InMemoryStore(stale)

        _publish(store, create_schema(), ValueError("broken schema"))

        assert list(store.files) == [stale.to_store_key()]

    def test_fails_without_writing_when_two_classes_map_to_one_key(self) -> None:
        schema = create_schema()
        store = InMemoryStore()

        assert _publish(store, schema, schema) == _report(
            failed=[
                FailedOperation(
                    OperationKind.PUBLISH,
                    schema.to_store_key(),
                    f"{__name__}._First and {__name__}._Second both publish this contract;"
                    " rename one of them.",
                )
            ]
        )
        assert store.files == {}


class TestPublishContractsWritePhase:
    def test_records_a_write_error_and_keeps_writing_the_rest(self) -> None:
        failing = create_schema(topic="orders")
        written = create_schema(topic="payments")
        store = InMemoryStore()
        store.errors[failing.to_store_key()] = OSError("S3 unavailable")

        assert _publish(store, failing, written) == _report(
            published=[written.to_store_key()],
            failed=[
                FailedOperation(OperationKind.PUBLISH, failing.to_store_key(), "S3 unavailable")
            ],
        )

    def test_a_write_error_skips_pruning(self) -> None:
        stale = create_schema(class_name="OldSchema")
        failing = create_schema()
        store = InMemoryStore(stale)
        store.errors[failing.to_store_key()] = OSError("S3 unavailable")

        assert _publish(store, failing).pruned == []
        assert stale.to_store_key() in store.files


class TestPublishContractsPrunePhase:
    @pytest.mark.parametrize("topic", ["orders", "orders/created"])
    def test_prunes_the_contract_of_a_renamed_class(self, topic: str) -> None:
        stale = create_schema(topic=topic, class_name="OrderSchema")
        current = create_schema(topic=topic, class_name="OrderSchemaV2")
        store = InMemoryStore(stale)

        assert _publish(store, current) == _report(
            published=[current.to_store_key()], pruned=[stale.to_store_key()]
        )
        assert list(store.files) == [current.to_store_key()]

    def test_keeps_contracts_of_other_repositories_and_objects_that_are_not_contracts(
        self,
    ) -> None:
        other = create_schema(repository="other-repo")
        store = InMemoryStore(other)
        foreign = ["orders/producer/test-repo/notes.md", "test-repo/OrderSchema.json"]
        store.files.update(dict.fromkeys(foreign, "x"))

        assert _publish(store, create_schema(class_name="Current")).pruned == []
        assert {other.to_store_key(), *foreign} <= set(store.files)

    def test_records_a_prune_error(self) -> None:
        stale = create_schema(class_name="OldSchema")
        store = InMemoryStore(stale)
        store.errors[stale.to_store_key()] = OSError("access denied")

        report = _publish(store, create_schema())

        assert report.failed == [
            FailedOperation(OperationKind.PRUNE, stale.to_store_key(), "access denied")
        ]
