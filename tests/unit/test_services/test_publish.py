import pytest
from marshmallow import Schema, fields

from contract_warden.domain.errors import ConfigurationError, NoContractsFoundError
from contract_warden.domain.participant import Role, contract
from contract_warden.domain.schema import ContractField, FieldType
from contract_warden.factory import get_class_parser
from contract_warden.services.publish import (
    FailedOperation,
    OperationKind,
    PublishReport,
    publish_contracts,
)
from tests.helpers import InMemoryStore, create_schema


@contract(topic="orders", role=Role.PRODUCER)
class OrderSchema(Schema):
    id = fields.Integer()


@contract(topic="orders", role=Role.CONSUMER)
class OrderEventSchema(Schema):
    id = fields.Integer()


@contract(topic="orders", role=Role.PRODUCER)
class BrokenSchema:
    pass


_ORDER = create_schema({"id": ContractField(FieldType.INTEGER)})
_ORDER_KEY = "orders/producer/test-repo/OrderSchema.json"
_EVENT_KEY = "orders/consumer/test-repo/OrderEventSchema.json"
_RENAMED = create_schema(class_name="OldOrderSchema")
_RENAMED_KEY = "orders/producer/test-repo/OldOrderSchema.json"
_GIT_REMOTE_KEY = "git-remotes/test-repo.txt"


def _publish(
    store: InMemoryStore,
    *classes: type,
    git_remote: str | None = None,
    allow_empty: bool = False,
) -> PublishReport:
    parse = get_class_parser("test-repo")
    return publish_contracts(
        store, parse, list(classes), "test-repo", git_remote=git_remote, allow_empty=allow_empty
    )


class TestWriting:
    def test_publishes_a_new_contract(self) -> None:
        store = InMemoryStore()

        report = _publish(store, OrderSchema)

        assert report == PublishReport(published=[_ORDER_KEY])
        assert store.files == InMemoryStore(_ORDER).files

    def test_updates_a_changed_contract(self) -> None:
        store = InMemoryStore(create_schema())

        report = _publish(store, OrderSchema)

        assert report == PublishReport(updated=[_ORDER_KEY])
        assert store.files == InMemoryStore(_ORDER).files

    def test_skips_an_unchanged_contract(self) -> None:
        store = InMemoryStore(_ORDER)

        assert _publish(store, OrderSchema) == PublishReport(unchanged=[_ORDER_KEY])

    def test_reports_a_failed_write_and_continues_without_pruning(self) -> None:
        store = InMemoryStore(_RENAMED)
        store.failing_keys = [_ORDER_KEY]

        report = _publish(store, OrderSchema, OrderEventSchema)

        assert report == PublishReport(
            published=[_EVENT_KEY],
            failed=[FailedOperation(OperationKind.PUBLISH, _ORDER_KEY, "access denied")],
        )


class TestParsing:
    def test_changes_nothing_when_a_class_cannot_be_parsed(self) -> None:
        store = InMemoryStore(_RENAMED)
        reason = (
            "Cannot detect schema framework for 'BrokenSchema'. Supported frameworks: marshmallow."
        )

        report = _publish(store, OrderSchema, BrokenSchema)

        assert report == PublishReport(
            failed=[FailedOperation(OperationKind.PUBLISH, "BrokenSchema", reason)]
        )
        assert list(store.files) == [_RENAMED_KEY]

    def test_changes_nothing_when_two_classes_share_a_key(self) -> None:
        store = InMemoryStore()
        reason = (
            f"{__name__}.OrderSchema and {__name__}.OrderSchema both publish this contract;"
            " rename one of them."
        )

        report = _publish(store, OrderSchema, OrderSchema)

        assert report == PublishReport(
            failed=[FailedOperation(OperationKind.PUBLISH, _ORDER_KEY, reason)]
        )
        assert store.files == {}

    def test_raises_when_there_are_no_classes(self) -> None:
        store = InMemoryStore(_ORDER)

        with pytest.raises(NoContractsFoundError, match="pass --allow-empty"):
            _publish(store)

        assert list(store.files) == [_ORDER_KEY]


class TestRepositoryName:
    def test_the_first_git_repository_to_publish_keeps_the_name(self) -> None:
        store = InMemoryStore()

        _publish(store, OrderSchema, git_remote="github.com/acme/orders")
        report = _publish(store, OrderSchema, git_remote="github.com/acme/orders")

        assert store.files[_GIT_REMOTE_KEY] == "github.com/acme/orders"
        assert report == PublishReport(unchanged=[_ORDER_KEY])

    def test_changes_nothing_when_another_git_repository_uses_the_name(self) -> None:
        store = InMemoryStore(_RENAMED)
        store.files[_GIT_REMOTE_KEY] = "github.com/acme/orders"

        with pytest.raises(ConfigurationError) as error:
            _publish(store, OrderSchema, git_remote="github.com/acme/billing")

        assert str(error.value) == (
            "repository 'test-repo' is already used by github.com/acme/orders. Choose another name"
            " for github.com/acme/billing, or delete 'git-remotes/test-repo.txt' from the store if"
            " the Git repository was renamed."
        )
        assert list(store.files) == [_RENAMED_KEY, _GIT_REMOTE_KEY]


class TestPruning:
    def test_removes_the_contract_of_a_renamed_class(self) -> None:
        store = InMemoryStore(_RENAMED)

        report = _publish(store, OrderSchema)

        assert report == PublishReport(published=[_ORDER_KEY], pruned=[_RENAMED_KEY])
        assert list(store.files) == [_ORDER_KEY]

    def test_keeps_other_repositories_and_other_files(self) -> None:
        store = InMemoryStore(_ORDER, create_schema(repository="other-repo"))
        store.files["orders/producer/test-repo/notes.md"] = "notes"

        report = _publish(store, allow_empty=True)

        assert report == PublishReport(pruned=[_ORDER_KEY])
        assert list(store.files) == [
            "orders/producer/other-repo/OrderSchema.json",
            "orders/producer/test-repo/notes.md",
        ]

    def test_reports_a_failed_removal(self) -> None:
        store = InMemoryStore(_RENAMED)
        store.failing_keys = [_RENAMED_KEY]

        report = _publish(store, OrderSchema)

        assert report.failed == [
            FailedOperation(OperationKind.PRUNE, _RENAMED_KEY, "access denied")
        ]
