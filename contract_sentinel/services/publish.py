import json
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from contract_sentinel.adapters.contract_store import ContractStore
from contract_sentinel.domain.errors import NoContractsFoundError
from contract_sentinel.domain.schema import ContractKey, ContractSchema


class OperationKind(StrEnum):
    PUBLISH = "publish"
    PRUNE = "prune"


@dataclass
class FailedOperation:
    operation: OperationKind
    key: str
    reason: str


@dataclass
class PublishReport:
    """Store keys by outcome. Pruned: this repository's contracts whose class no longer exists."""

    published: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    pruned: list[str] = field(default_factory=list)
    failed: list[FailedOperation] = field(default_factory=list)


def publish_contracts(
    store: ContractStore,
    parse: Callable[[type], ContractSchema],
    classes: list[type],
    repository: str,
    *,
    allow_empty: bool = False,
) -> PublishReport:
    """Write the contracts of all local classes, then prune the ones that no longer exist.

    Nothing is written unless every class parses, and nothing is pruned unless every write
    succeeds. A scan without classes raises unless *allow_empty*, because it would prune everything.
    """
    report = PublishReport()
    contracts = _parse_classes(classes, parse, report)
    if report.failed:
        return report
    if not contracts and not allow_empty:
        raise NoContractsFoundError(
            "No @contract classes found in the project, so publishing would remove every contract"
            f" '{repository}' has published. Check `exclude`, or pass --allow-empty to remove them."
        )

    for key, contract in contracts.items():
        _write_contract(store, key, contract, report)
    if not report.failed:
        _prune_contracts(store, repository, contracts, report)
    return report


def _parse_classes(
    classes: list[type], parse: Callable[[type], ContractSchema], report: PublishReport
) -> dict[str, ContractSchema]:
    """Return the contracts by store key, recording every class that fails."""
    contracts: dict[str, ContractSchema] = {}
    class_paths: dict[str, str] = {}
    for cls in classes:
        try:
            contract = parse(cls)
        except Exception as error:
            failure = FailedOperation(OperationKind.PUBLISH, cls.__name__, str(error))
            report.failed.append(failure)
            continue

        key = contract.to_store_key()
        class_path = f"{cls.__module__}.{cls.__qualname__}"
        if key in contracts:
            reason = (
                f"{class_paths[key]} and {class_path} both publish this contract;"
                " rename one of them."
            )
            report.failed.append(FailedOperation(OperationKind.PUBLISH, key, reason))
            continue
        contracts[key] = contract
        class_paths[key] = class_path
    return contracts


def _write_contract(
    store: ContractStore, key: str, contract: ContractSchema, report: PublishReport
) -> None:
    content = json.dumps(contract.to_dict(), sort_keys=True)
    try:
        stored_content = store.get_file(key)
        if stored_content == content:
            report.unchanged.append(key)
            return
        store.put_file(key, content)
    except Exception as error:
        report.failed.append(FailedOperation(OperationKind.PUBLISH, key, str(error)))
        return
    if stored_content is None:
        report.published.append(key)
    else:
        report.updated.append(key)


def _prune_contracts(
    store: ContractStore,
    repository: str,
    contracts: dict[str, ContractSchema],
    report: PublishReport,
) -> None:
    for key in store.list_files():
        contract_key = ContractKey.parse(key)
        if contract_key is None or contract_key.repository != repository or key in contracts:
            continue
        try:
            store.delete_file(key)
            report.pruned.append(key)
        except Exception as error:
            report.failed.append(FailedOperation(OperationKind.PRUNE, key, str(error)))
