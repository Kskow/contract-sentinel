from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import marshmallow
import pytest

from contract_sentinel.adapters.contract_store import S3ContractStore
from contract_sentinel.adapters.schema_parsers.marshmallow import MarshmallowParser
from contract_sentinel.config import Config
from contract_sentinel.domain.errors import (
    ConfigurationError,
    MissingDependencyError,
    UnsupportedFrameworkError,
)
from contract_sentinel.domain.framework import Framework
from contract_sentinel.domain.participant import Role, contract
from contract_sentinel.factory import get_class_parser, get_parser, get_store

if TYPE_CHECKING:
    from contract_sentinel.adapters.schema_parsers.parser import SchemaParser


def _config(*, s3_bucket: str | None = "test-bucket", s3_prefix: str = "contract_tests") -> Config:
    return Config(repository="my-service", s3_bucket=s3_bucket, s3_prefix=s3_prefix)


class TestGetParser:
    def test_returns_marshmallow3_parser_for_marshmallow_framework(self) -> None:
        parser = get_parser(Framework.MARSHMALLOW, "my-service")

        assert isinstance(parser, MarshmallowParser)

    def test_marshmallow_parser_carries_the_supplied_repository(self) -> None:
        parser = get_parser(Framework.MARSHMALLOW, "order-service")

        assert isinstance(parser, MarshmallowParser)
        assert parser._repository == "order-service"

    def test_raises_unsupported_framework_error_with_descriptive_message(self) -> None:
        with pytest.raises(UnsupportedFrameworkError) as exc_info:
            get_parser("bogus", "my-service")  # type: ignore[arg-type]

        assert str(exc_info.value) == (
            "No adapter registered for framework 'bogus'. Supported frameworks: marshmallow."
        )

    def test_raises_missing_dependency_error_when_marshmallow_not_installed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(sys.modules, "marshmallow", None)
        # The adapter imports marshmallow at module level; drop its cached copy to re-import it.
        monkeypatch.delitem(sys.modules, "contract_sentinel.adapters.schema_parsers.marshmallow")

        with pytest.raises(MissingDependencyError) as exc_info:
            get_parser(Framework.MARSHMALLOW, "my-service")

        assert str(exc_info.value) == (
            "framework 'marshmallow' requires the marshmallow extra.\n"
            "Install it with: pip install contract-sentinel[marshmallow]"
        )


class TestGetClassParser:
    def test_parses_a_contract_class_with_the_repository(self) -> None:
        @contract(topic="orders", role=Role.PRODUCER)
        class OrderSchema(marshmallow.Schema):
            id = marshmallow.fields.Integer()

        schema = get_class_parser("my-service")(OrderSchema)

        assert (schema.repository, schema.class_name) == ("my-service", "OrderSchema")

    def test_builds_one_parser_per_framework(self, monkeypatch: pytest.MonkeyPatch) -> None:
        built: list[Framework] = []

        def counting_get_parser(framework: Framework, repository: str) -> SchemaParser:
            built.append(framework)
            return get_parser(framework, repository)

        monkeypatch.setattr("contract_sentinel.factory.get_parser", counting_get_parser)

        @contract(topic="orders", role=Role.PRODUCER)
        class First(marshmallow.Schema):
            pass

        @contract(topic="orders", role=Role.CONSUMER)
        class Second(marshmallow.Schema):
            pass

        parse = get_class_parser("my-service")
        parse(First)
        parse(Second)

        assert built == [Framework.MARSHMALLOW]


class TestGetStore:
    def test_s3_store_is_wired_with_config_bucket_and_prefix(self) -> None:
        store = get_store(_config(s3_bucket="contracts-bucket", s3_prefix="sentinel/v1"))

        # Narrow the type so ty resolves private attributes on the concrete class.
        assert isinstance(store, S3ContractStore)
        assert store._bucket == "contracts-bucket"
        assert store._prefix == "sentinel/v1"

    def test_s3_store_raises_when_no_bucket_is_configured(self) -> None:
        with pytest.raises(ConfigurationError, match="store 's3' requires a bucket"):
            get_store(_config(s3_bucket=None))

    def test_raises_missing_dependency_error_when_boto3_not_installed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(sys.modules, "boto3", None)

        with pytest.raises(MissingDependencyError) as exc_info:
            get_store(_config())

        assert str(exc_info.value) == (
            "store 's3' requires the s3 extra.\nInstall it with: pip install contract-sentinel[s3]"
        )
