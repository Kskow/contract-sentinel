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
from contract_warden.domain.report import ContractReport, PairViolations, ValidationReport
from contract_warden.domain.rules.engine import validate_contract
from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractKey, ContractSchema

logger = logging.getLogger(__name__)


def validate_contracts(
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
    published_schemas, unreadable_pairs = _read_contracts(store, local_topics, repository)
    schemas = published_schemas + local_schemas

    reports: dict[str, ContractReport] = {}
    for local_schema in local_schemas:
        topic = local_schema.topic
        counterparts = [schema for schema in schemas if schema.is_counterpart_of(local_schema)]
        pairs = validate_contract(topic, [local_schema, *counterparts]).pairs
        report = reports.setdefault(topic, ContractReport(topic, []))
        for pair in pairs + unreadable_pairs[topic]:
            if pair not in report.pairs:
                report.pairs.append(pair)
    return ValidationReport(list(reports.values()))


def _parse_class(parse: Callable[[type], ContractSchema], cls: type) -> ContractSchema:
    try:
        return parse(cls)
    except Exception as error:
        raise SchemaParseError(
            f"Could not parse {cls.__module__}.{cls.__qualname__}: {type(error).__name__}: {error}"
        ) from error


def _read_contracts(
    store: ContractStore, topics: set[str], repository: str
) -> tuple[list[ContractSchema], dict[str, list[PairViolations]]]:
    """Return the contracts on *topics*, and by topic a warning for each in an unsupported format.

    Those of *repository* itself are skipped: its local schemas replace them.
    """
    schemas = []
    unreadable_pairs = defaultdict(list)
    for file in sorted(store.list_files()):
        key = ContractKey.parse(file)
        if key is None:
            logger.warning("Ignoring '%s' in the store: not a contract.", file)
            continue
        if key.topic not in topics or key.repository == repository:
            continue
        content = store.get_file(file)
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
    violation = Violation(RuleName.UNSUPPORTED_FORMAT, Severity.WARNING, "", reason)
    if key.role is Role.PRODUCER:
        return PairViolations(schema_id, None, [violation])
    return PairViolations(None, schema_id, [violation])
