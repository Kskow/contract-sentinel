from __future__ import annotations

import dataclasses
import json
from enum import StrEnum
from typing import TYPE_CHECKING

from contract_sentinel.domain.errors import NoContractsFoundError
from contract_sentinel.domain.schema import ContractKey

if TYPE_CHECKING:
    from collections.abc import Callable

    from contract_sentinel.adapters.contract_store import ContractStore
    from contract_sentinel.domain.schema import ContractSchema


class OperationKind(StrEnum):
    PUBLISH = "publish"
    PRUNE = "prune"


@dataclasses.dataclass
class FailedOperation:
    """A publish or prune operation that failed, with the key and reason."""

    operation: OperationKind
    key: str
    reason: str


@dataclasses.dataclass
class PublishReport:
    """Summary of a publish_contracts run.

    published — keys of contracts written for the first time (key did not exist yet).
    updated   — keys of contracts rewritten because their content changed.
    unchanged — keys of contracts whose content was identical; no write was made.
    pruned    — keys deleted from the store because they belong to this repository
                but were not found in the current local scan (renamed / removed class).
    failed    — operations (publish or prune) that raised an exception.  Parse
                failures abort the write phase entirely; write/prune failures are
                collected per-key and the run continues.
    """

    published: list[str] = dataclasses.field(default_factory=list)
    updated: list[str] = dataclasses.field(default_factory=list)
    unchanged: list[str] = dataclasses.field(default_factory=list)
    pruned: list[str] = dataclasses.field(default_factory=list)
    failed: list[FailedOperation] = dataclasses.field(default_factory=list)


def publish_contracts(
    store: ContractStore,
    parse: Callable[[type], ContractSchema],
    loader: Callable[[], list[type]],
    repository: str,
    *,
    allow_empty: bool = False,
) -> PublishReport:
    """Publish local schemas to the store in three distinct phases.

    Phase 1 — Parse: every class is parsed before anything is written.
    If any class fails (unsupported framework, missing extra, broken schema), or two
    classes map to the same store key, all errors are collected and the function
    returns immediately without touching the store.  This prevents a partial publish.
    A scan that finds no classes raises ``NoContractsFoundError`` unless *allow_empty*,
    since pruning would then delete every contract the repository has published.

    Phase 2 — Write: only reached when all classes parsed successfully.
    Each contract is compared against its stored content; the store is written
    only when the key is new or the content has changed.  Store errors here are
    caught per-key and collected in the report — the write phase is best-effort
    because S3 offers no multi-object atomicity.

    Phase 3 — Prune: only reached when both Phase 1 and Phase 2 had zero
    failures, meaning the local scan is trusted as complete.  Any store key
    that (a) belongs to this repository and (b) was not produced by the
    current scan is deleted — it represents a class that was renamed or
    removed.  Keys that are not contract keys, or belong to other repositories,
    are never touched.
    """
    report = PublishReport()
    contracts = _parse_all(loader, parse, report)
    if report.failed:
        return report
    if not contracts and not allow_empty:
        raise NoContractsFoundError(
            "No @contract classes found in the project, so publishing would remove every contract"
            f" '{repository}' has published. Check `exclude`, or pass --allow-empty to remove them."
        )
    _write_all(store, contracts, report)
    if not report.failed:
        _prune_stale(store, repository, report)
    return report


def _parse_all(
    loader: Callable[[], list[type]],
    parse: Callable[[type], ContractSchema],
    report: PublishReport,
) -> list[ContractSchema]:
    """Parse every discovered class, recording each failure in *report* rather than stopping."""
    contracts: list[ContractSchema] = []
    owners: dict[str, type] = {}
    for cls in loader():
        try:
            schema = parse(cls)
        except Exception as exc:
            report.failed.append(FailedOperation(OperationKind.PUBLISH, cls.__name__, str(exc)))
            continue
        key = schema.to_store_key()
        # Two classes on one key would overwrite each other's contract in the store.
        if (owner := owners.setdefault(key, cls)) is not cls:
            reason = (
                f"{owner.__module__}.{owner.__qualname__} and {cls.__module__}.{cls.__qualname__}"
                " both publish this contract; rename one of them."
            )
            report.failed.append(FailedOperation(OperationKind.PUBLISH, key, reason))
        else:
            contracts.append(schema)
    return contracts


def _write_all(
    store: ContractStore, contracts: list[ContractSchema], report: PublishReport
) -> None:
    """Write each new or changed contract; a store error is recorded per key."""
    for schema in contracts:
        key = schema.to_store_key()
        content = json.dumps(schema.to_dict(), sort_keys=True)
        try:
            stored = store.get_file(key)
            if stored != content:
                store.put_file(key, content)
        except Exception as exc:
            report.failed.append(FailedOperation(OperationKind.PUBLISH, key, str(exc)))
            continue
        if stored is None:
            report.published.append(key)
        elif stored != content:
            report.updated.append(key)
        else:
            report.unchanged.append(key)


def _prune_stale(store: ContractStore, repository: str, report: PublishReport) -> None:
    """Delete this repository's store keys that the current scan did not produce."""
    current_keys = {*report.published, *report.updated, *report.unchanged}
    for key in store.list_files(""):
        contract_key = ContractKey.parse(key)
        if not contract_key or contract_key.repository != repository or key in current_keys:
            continue
        try:
            store.delete_file(key)
        except Exception as exc:
            report.failed.append(FailedOperation(OperationKind.PRUNE, key, str(exc)))
        else:
            report.pruned.append(key)
