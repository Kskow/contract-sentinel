from collections.abc import Callable

from contract_sentinel.adapters.contract_store import ContractStore, S3ContractStore
from contract_sentinel.adapters.schema_parsers.parser import SchemaParser
from contract_sentinel.config import Config, StoreBackend
from contract_sentinel.domain.errors import ConfigurationError, MissingDependencyError
from contract_sentinel.domain.framework import Framework, detect_framework
from contract_sentinel.domain.schema import ContractSchema


def get_class_parser(repository: str) -> Callable[[type], ContractSchema]:
    """Return a function that parses any @contract class, whatever its framework."""

    def parse(cls: type) -> ContractSchema:
        return get_parser(detect_framework(cls), repository).parse(cls)

    return parse


def get_parser(framework: Framework, repository: str) -> SchemaParser:
    match framework:
        case Framework.MARSHMALLOW:
            try:
                from contract_sentinel.adapters.schema_parsers.marshmallow import MarshmallowParser
            except ImportError as error:
                raise MissingDependencyError(
                    "framework 'marshmallow' requires the marshmallow extra.\n"
                    "Install it with: pip install contract-sentinel[marshmallow]"
                ) from error
            return MarshmallowParser(repository)


def get_store(config: Config) -> ContractStore:
    match config.store:
        case StoreBackend.S3:
            if not config.s3_bucket:
                raise ConfigurationError(
                    "store 's3' requires a bucket — set s3_bucket in [tool.sentinel] or the"
                    " SENTINEL_S3_BUCKET env var."
                )
            try:
                return S3ContractStore(config.s3_bucket, config.s3_prefix)
            except ImportError as error:
                raise MissingDependencyError(
                    "store 's3' requires the s3 extra.\n"
                    "Install it with: pip install contract-sentinel[s3]"
                ) from error
