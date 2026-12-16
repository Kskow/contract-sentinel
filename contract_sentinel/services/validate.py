from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import TYPE_CHECKING

from contract_sentinel.domain.errors import (
    InvalidContractError,
    NoContractsFoundError,
    SchemaParseError,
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
    *allow_empty*, so a misconfigured project fails CI instead of passing with nothing checked.
    """
    classes = loader()
    if not classes and not allow_empty:
        raise NoContractsFoundError(
            "No @contract classes found in the project. Check `exclude`, or pass --allow-empty."
        )
    local_schemas = [_parse(parse, cls) for cls in classes]
    topics = {schema.topic for schema in local_schemas}
    keys = _contract_keys(store)
    published, skipped = _read_published(
        store, (key for key in keys if key.topic in topics and key.repository != repository)
    )
    pool = published + local_schemas
    reports: list[ContractReport] = []
    for local in local_schemas:
        counterparts = [s for s in pool if s.topic == local.topic and s.role != local.role]
        report = validate_contract(local.topic, [local, *counterparts])
        report.pairs += skipped.get(local.topic, [])
        reports.append(report)
    return ValidationReport(contracts=reports)


def validate_published_contracts(store: ContractStore) -> ValidationReport:
    """Validate all contracts already published to the store against each other."""
    published, skipped = _read_published(store, _contract_keys(store))
    by_topic: dict[str, list[ContractSchema]] = defaultdict(list)
    for schema in published:
        by_topic[schema.topic].append(schema)
    reports: list[ContractReport] = []
    for topic in dict.fromkeys([*by_topic, *skipped]):
        report = validate_contract(topic, by_topic[topic])
        report.pairs += skipped.get(topic, [])
        reports.append(report)
    return ValidationReport(contracts=reports)


def _read_published(
    store: ContractStore, keys: Iterable[ContractKey]
) -> tuple[list[ContractSchema], dict[str, list[PairViolations]]]:
    """Return the readable contracts, and per topic a warning pair for each unreadable one."""
    schemas: list[ContractSchema] = []
    skipped: dict[str, list[PairViolations]] = defaultdict(list)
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
            skipped[key.topic].append(pair)
            continue
        if schema is not None:
            schemas.append(schema)
    return schemas, skipped


def _parse(parse: Callable[[type], ContractSchema], cls: type) -> ContractSchema:
    try:
        return parse(cls)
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
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise InvalidContractError(
            f"Stored contract {key} is not valid: {type(exc).__name__}: {exc}."
            " Delete it or republish it with `sentinel publish-contracts`."
        ) from exc
