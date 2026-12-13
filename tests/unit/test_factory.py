from __future__ import annotations

import sys

import pytest

from contract_sentinel.adapters.contract_store import S3ContractStore
from contract_sentinel.adapters.schema_parsers.marshmallow import MarshmallowParser
from contract_sentinel.config import Config
from contract_sentinel.domain.errors import (
    ConfigurationError,
    MissingDependencyError,
    UnsupportedFrameworkError,
    UnsupportedStorageError,
)
from contract_sentinel.domain.framework import Framework
from contract_sentinel.factory import get_parser, get_store


def _config(
    *, s3_bucket: str | None = "test-bucket", s3_path: str = "contract_tests", store: str = "s3"
) -> Config:
    return Config(
        name="my-service",
        s3_bucket=s3_bucket,
        s3_path=s3_path,
        store=store,
    )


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

        with pytest.raises(MissingDependencyError) as exc_info:
            get_parser(Framework.MARSHMALLOW, "my-service")

        assert str(exc_info.value) == (
            "framework 'marshmallow' requires the marshmallow extra.\n"
            "Install it with: pip install contract-sentinel[marshmallow]"
        )


class TestGetStore:
    def test_s3_store_is_wired_with_config_bucket_and_path(self) -> None:
        store = get_store(_config(s3_bucket="contracts-bucket", s3_path="sentinel/v1"))

        # Narrow the type so ty resolves private attributes on the concrete class.
        assert isinstance(store, S3ContractStore)
        assert store._bucket == "contracts-bucket"
        assert store._path == "sentinel/v1"

    def test_raises_unsupported_storage_error_with_descriptive_message(self) -> None:
        with pytest.raises(UnsupportedStorageError) as exc_info:
            get_store(_config(store="gcs"))

        assert str(exc_info.value) == "Unrecognised store 'gcs'. Valid options: 's3'."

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
