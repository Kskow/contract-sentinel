from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.config import StoreBackend
from contract_sentinel.domain.errors import (
    ConfigurationError,
    MissingDependencyError,
    UnsupportedFrameworkError,
)
from contract_sentinel.domain.framework import Framework, detect_framework

if TYPE_CHECKING:
    from collections.abc import Callable

    from contract_sentinel.adapters.contract_store import ContractStore
    from contract_sentinel.adapters.schema_parsers.parser import SchemaParser
    from contract_sentinel.config import Config
    from contract_sentinel.domain.schema import ContractSchema


def get_class_parser(repository: str) -> Callable[[type], ContractSchema]:
    """Return a function that parses any @contract class, whatever its framework.

    One parser is built per framework on first use and reused for later classes.
    """
    parsers: dict[Framework, SchemaParser] = {}

    def parse(cls: type) -> ContractSchema:
        framework = detect_framework(cls)
        if framework not in parsers:
            parsers[framework] = get_parser(framework, repository)
        return parsers[framework].parse(cls)

    return parse


def get_parser(framework: Framework, repository: str) -> SchemaParser:
    """Instantiate the parser adapter for the detected schema framework."""
    match framework:
        case Framework.MARSHMALLOW:
            try:
                from contract_sentinel.adapters.schema_parsers.marshmallow import (
                    MarshmallowParser,
                )
            except ImportError as exc:
                raise MissingDependencyError(
                    "framework 'marshmallow' requires the marshmallow extra.\n"
                    "Install it with: pip install contract-sentinel[marshmallow]"
                ) from exc
            return MarshmallowParser(repository=repository)
        case _:
            raise UnsupportedFrameworkError(
                f"No adapter registered for framework '{framework}'. "
                f"Supported frameworks: {', '.join(Framework)}."
            )


def get_store(config: Config) -> ContractStore:
    """Instantiate the contract store adapter for the configured storage backend."""
    match config.store:
        case StoreBackend.S3:
            from contract_sentinel.adapters.contract_store import S3ContractStore

            if not config.s3_bucket:
                raise ConfigurationError(
                    "store 's3' requires a bucket — set s3_bucket in [tool.sentinel] or the"
                    " SENTINEL_S3_BUCKET env var."
                )
            try:
                return S3ContractStore(bucket=config.s3_bucket, prefix=config.s3_prefix)
            except ImportError as exc:
                raise MissingDependencyError(
                    "store 's3' requires the s3 extra.\n"
                    "Install it with: pip install contract-sentinel[s3]"
                ) from exc
