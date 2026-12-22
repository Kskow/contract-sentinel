import json
import logging
from collections import defaultdict
from collections.abc import Callable

from contract_warden.adapters.contract_store import ContractStore
from contract_warden.domain.errors import (
    InvalidContractError,
    NoContractsFoundError,
    SchemaParseError,
    UnsupportedContractFormatError,
)
from contract_warden.domain.participant import Role
from contract_warden.domain.report import PairViolations, ValidationReport
from contract_warden.domain.rules.engine import validate_contract
from contract_warden.domain.rules.unsupported_format import unsupported_format_violation
from contract_warden.domain.schema import GIT_REMOTES_DIRECTORY, ContractKey, ContractSchema

logger = logging.getLogger(__name__)


def validate_local_contracts(
    store: ContractStore,
    parse: Callable[[type], ContractSchema],
    classes: list[type],
    repository: str,
    *,
    allow_empty: bool = False,
) -> ValidationReport:
    """Compare local schemas with each other and with what other repositories have published.

    A scan without classes raises unless *allow_empty*, so that a misconfigured project fails CI.
    """
    if not classes and not allow_empty:
        raise NoContractsFoundError(
            "No @contract classes found in the project. Check `exclude`, or pass --allow-empty."
        )
    local_schemas = [_parse_class(parse, cls) for cls in classes]
    local_topics = {schema.topic for schema in local_schemas}

    published_keys = []
    for key in _list_contract_keys(store):
        # The local schemas replace everything this repository has published.
        if key.topic in local_topics and key.repository != repository:
            published_keys.append(key)
    published_schemas, unreadable_pairs = _read_contracts(store, published_keys)

    reports = []
    for local_schema in local_schemas:
        topic = local_schema.topic
        schemas = [local_schema]
        for schema in published_schemas + local_schemas:
            if schema.topic == topic and schema.role is not local_schema.role:
                schemas.append(schema)
        report = validate_contract(topic, schemas)
        report.pairs += unreadable_pairs[topic]
        reports.append(report)
    return ValidationReport(reports)


def validate_published_contracts(store: ContractStore) -> ValidationReport:
    """Compare all published contracts with each other."""
    schemas, unreadable_pairs = _read_contracts(store, _list_contract_keys(store))
    schemas_by_topic = defaultdict(list)
    for schema in schemas:
        schemas_by_topic[schema.topic].append(schema)

    reports = []
    for topic in sorted({*schemas_by_topic, *unreadable_pairs}):
        report = validate_contract(topic, schemas_by_topic[topic])
        report.pairs += unreadable_pairs[topic]
        reports.append(report)
    return ValidationReport(reports)


def _parse_class(parse: Callable[[type], ContractSchema], cls: type) -> ContractSchema:
    try:
        return parse(cls)
    except Exception as error:
        raise SchemaParseError(
            f"Could not parse {cls.__module__}.{cls.__qualname__}: {type(error).__name__}: {error}"
        ) from error


def _list_contract_keys(store: ContractStore) -> list[ContractKey]:
    contract_keys = []
    for key in sorted(store.list_files()):
        contract_key = ContractKey.parse(key)
        if contract_key is not None:
            contract_keys.append(contract_key)
        elif not key.startswith(GIT_REMOTES_DIRECTORY):
            logger.warning("Ignoring '%s' in the store: not a contract.", key)
    return contract_keys


def _read_contracts(
    store: ContractStore, keys: list[ContractKey]
) -> tuple[list[ContractSchema], dict[str, list[PairViolations]]]:
    """Return the contracts, and by topic a warning for each one in an unsupported format."""
    schemas = []
    unreadable_pairs = defaultdict(list)
    for key in keys:
        content = store.get_file(str(key))
        if content is None:  # deleted since it was listed
            continue
        try:
            schemas.append(ContractSchema.from_dict(json.loads(content)))
        except UnsupportedContractFormatError as error:
            unreadable_pairs[key.topic].append(_unreadable_pair(key, str(error)))
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise InvalidContractError(
                f"Stored contract {key} is not valid: {type(error).__name__}: {error}."
                " Delete it or republish it with `contract-warden publish-contracts`."
            ) from error
    return schemas, unreadable_pairs


def _unreadable_pair(key: ContractKey, reason: str) -> PairViolations:
    schema_id = f"{key.repository}/{key.class_name}"
    return PairViolations(
        producer_id=schema_id if key.role is Role.PRODUCER else None,
        consumer_id=schema_id if key.role is Role.CONSUMER else None,
        violations=[unsupported_format_violation(reason)],
    )
