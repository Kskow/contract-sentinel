from __future__ import annotations

import dataclasses
import json
import logging
from collections import defaultdict
from typing import TYPE_CHECKING

from contract_sentinel.domain.errors import (
    InvalidContractError,
    NoContractsFoundError,
    SchemaParseError,
    SentinelError,
    UnsupportedContractFormatError,
)
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.report import ContractReport, PairViolations, ValidationReport
from contract_sentinel.domain.rules.engine import validate_contract
from contract_sentinel.domain.rules.unsupported_format import unsupported_format_violation
from contract_sentinel.domain.schema import ContractKey, ContractSchema

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from contract_sentinel.adapters.contract_store import ContractStore

logger = logging.getLogger(__name__)


def validate_local_contracts(
    store: ContractStore,
    parse: Callable[[type], ContractSchema],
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
    local_schemas = [_parse(parse, cls) for cls in classes]
    topics = {schema.topic for schema in local_schemas}
    keys = _contract_keys(store)
    published = _read_published(
        store, (key for key in keys if key.topic in topics and key.repository != repository)
    )
    pool = published.schemas + local_schemas
    reports: list[ContractReport] = []
    for local in local_schemas:
        report = validate_contract([local, *_counterparts(local, pool)])
        report.pairs += published.skipped.get(local.topic, [])
        reports.append(report)
    return ValidationReport(contracts=reports)


def validate_published_contracts(store: ContractStore) -> ValidationReport:
    """Validate all contracts already published to the store against each other."""
    published = _read_published(store, _contract_keys(store))
    by_topic: dict[str, list[ContractSchema]] = defaultdict(list)
    for schema in published.schemas:
        by_topic[schema.topic].append(schema)
    reports: list[ContractReport] = []
    for topic in dict.fromkeys([*by_topic, *published.skipped]):
        pairs = validate_contract(by_topic[topic]).pairs if by_topic[topic] else []
        reports.append(ContractReport(topic, pairs + published.skipped.get(topic, [])))
    return ValidationReport(contracts=reports)


@dataclasses.dataclass
class _Published:
    """Readable published contracts, and a warning pair per topic for each unreadable one."""

    schemas: list[ContractSchema] = dataclasses.field(default_factory=list)
    skipped: dict[str, list[PairViolations]] = dataclasses.field(default_factory=dict)


def _read_published(store: ContractStore, keys: Iterable[ContractKey]) -> _Published:
    published = _Published()
    for key in keys:
        try:
            schema = _load(store, key)
        except UnsupportedContractFormatError as exc:
            schema_id = f"{key.repository}/{key.class_name}"
            is_producer = key.role is Role.PRODUCER
            pair = PairViolations(
                producer_id=schema_id if is_producer else None,
                consumer_id=None if is_producer else schema_id,
                violations=[unsupported_format_violation(str(exc))],
            )
            published.skipped.setdefault(key.topic, []).append(pair)
            continue
        if schema is not None:
            published.schemas.append(schema)
    return published


def _counterparts(local: ContractSchema, pool: list[ContractSchema]) -> list[ContractSchema]:
    return [schema for schema in pool if schema.topic == local.topic and schema.role != local.role]


def _parse(parse: Callable[[type], ContractSchema], cls: type) -> ContractSchema:
    try:
        return parse(cls)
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
