from __future__ import annotations

import json
from collections import defaultdict
from typing import TYPE_CHECKING

from contract_sentinel.domain.errors import NoContractsFoundError
from contract_sentinel.domain.framework import detect_framework
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.report import ValidationReport
from contract_sentinel.domain.rules.engine import validate_contract
from contract_sentinel.domain.schema import ContractSchema

if TYPE_CHECKING:
    from collections.abc import Callable

    from contract_sentinel.adapters.contract_store import ContractStore
    from contract_sentinel.adapters.schema_parsers.parser import SchemaParser
    from contract_sentinel.domain.framework import Framework
    from contract_sentinel.domain.report import ContractReport


def validate_local_contracts(
    store: ContractStore,
    parser: Callable[[Framework, str], SchemaParser],
    loader: Callable[[], list[type]],
    repository: str,
    *,
    allow_empty: bool = False,
) -> ValidationReport:
    """Validate local schemas against their published counterparts on the store.

    A scan that finds no classes raises ``NoContractsFoundError`` unless *allow_empty*, so a
    misconfigured ``--path`` fails CI instead of passing with nothing checked.
    """
    classes = loader()
    if not classes and not allow_empty:
        raise NoContractsFoundError(
            "No @contract classes found under --path. Check --path, or pass --allow-empty."
        )
    contracts: list[ContractReport] = []
    for cls in classes:
        local_schema = parser(detect_framework(cls), repository).parse(cls)
        contracts.append(_validate_local_contract(store, local_schema))
    return ValidationReport(contracts=contracts)


def _validate_local_contract(store: ContractStore, local_schema: ContractSchema) -> ContractReport:
    """Validate one local schema against its counterparts from the store."""
    opposite_role = Role.CONSUMER if local_schema.role is Role.PRODUCER else Role.PRODUCER
    counterparts: list[ContractSchema] = []
    for key in sorted(store.list_files(f"{local_schema.topic}/")):
        # Keys are <topic>/<role>/<repository>/<class>.json; the prefix also matches nested topics.
        topic, role, _, _ = key.rsplit("/", 3)
        if topic != local_schema.topic or role != opposite_role:
            continue
        if (schema := _load(store, key)) is not None:
            counterparts.append(schema)
    return validate_contract([local_schema, *counterparts])


def validate_published_contracts(store: ContractStore) -> ValidationReport:
    """Validate all contracts already published to the store against each other."""
    by_topic: dict[str, list[ContractSchema]] = defaultdict(list)
    for key in sorted(store.list_files("")):
        if (schema := _load(store, key)) is not None:
            by_topic[schema.topic].append(schema)
    return ValidationReport(contracts=[validate_contract(schemas) for schemas in by_topic.values()])


def _load(store: ContractStore, key: str) -> ContractSchema | None:
    # None when the contract was deleted between listing and reading, e.g. by a concurrent prune.
    content = store.get_file(key)
    return ContractSchema.from_dict(json.loads(content)) if content is not None else None
