from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import TYPE_CHECKING

from contract_sentinel.domain.errors import (
    InvalidContractError,
    NoContractsFoundError,
    SchemaParseError,
    SentinelError,
)
from contract_sentinel.domain.framework import detect_framework
from contract_sentinel.domain.report import ValidationReport
from contract_sentinel.domain.rules.engine import validate_contract
from contract_sentinel.domain.schema import ContractKey, ContractSchema

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from contract_sentinel.adapters.contract_store import ContractStore
    from contract_sentinel.adapters.schema_parsers.parser import SchemaParser
    from contract_sentinel.domain.framework import Framework

logger = logging.getLogger(__name__)


def validate_local_contracts(
    store: ContractStore,
    parser: Callable[[Framework, str], SchemaParser],
    loader: Callable[[], list[type]],
    repository: str,
    *,
    allow_empty: bool = False,
) -> ValidationReport:
    """Validate local schemas against their counterparts: published ones and local ones.

    The local scan replaces everything *repository* has published, so its published contracts
    are left out. A scan that finds no classes raises ``NoContractsFoundError`` unless
    *allow_empty*, so a misconfigured ``--path`` fails CI instead of passing with nothing checked.
    """
    classes = loader()
    if not classes and not allow_empty:
        raise NoContractsFoundError(
            "No @contract classes found under --path. Check --path, or pass --allow-empty."
        )
    local_schemas = [_parse(parser, cls, repository) for cls in classes]
    topics = {schema.topic for schema in local_schemas}
    published = [
        _load(store, key)
        for key in _contract_keys(store)
        if key.topic in topics and key.repository != repository
    ]
    pool = [schema for schema in published if schema is not None] + local_schemas
    reports = [validate_contract([local, *_counterparts(local, pool)]) for local in local_schemas]
    return ValidationReport(contracts=reports)


def _counterparts(local: ContractSchema, pool: list[ContractSchema]) -> list[ContractSchema]:
    return [schema for schema in pool if schema.topic == local.topic and schema.role != local.role]


def validate_published_contracts(store: ContractStore) -> ValidationReport:
    """Validate all contracts already published to the store against each other."""
    by_topic: dict[str, list[ContractSchema]] = defaultdict(list)
    for key in _contract_keys(store):
        if (schema := _load(store, key)) is not None:
            by_topic[schema.topic].append(schema)
    return ValidationReport(contracts=[validate_contract(schemas) for schemas in by_topic.values()])


def _parse(
    parser: Callable[[Framework, str], SchemaParser], cls: type, repository: str
) -> ContractSchema:
    try:
        return parser(detect_framework(cls), repository).parse(cls)
    except SentinelError:
        raise
    except Exception as exc:
        raise SchemaParseError(
            f"Could not parse {cls.__module__}.{cls.__qualname__}: {type(exc).__name__}: {exc}"
        ) from exc


def _contract_keys(store: ContractStore) -> Iterator[ContractKey]:
    """Yield every contract key in the store, sorted; other objects are skipped with a warning."""
    for raw_key in sorted(store.list_files("")):
        if (key := ContractKey.parse(raw_key)) is None:
            logger.warning("Ignoring '%s' in the store: not a contract.", raw_key)
        else:
            yield key


def _load(store: ContractStore, key: ContractKey) -> ContractSchema | None:
    # None when the contract was deleted between listing and reading, e.g. by a concurrent prune.
    content = store.get_file(str(key))
    if content is None:
        return None
    try:
        return ContractSchema.from_dict(json.loads(content))
    except SentinelError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise InvalidContractError(
            f"Stored contract {key} is not valid: {type(exc).__name__}: {exc}."
            " Delete it or republish it with `sentinel publish-contracts`."
        ) from exc
