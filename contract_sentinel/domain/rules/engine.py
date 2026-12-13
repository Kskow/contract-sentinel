from __future__ import annotations

import itertools
from typing import TYPE_CHECKING

from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.report import ContractReport, PairViolations
from contract_sentinel.domain.rules.allowed_values_mismatch import check_allowed_values_mismatch
from contract_sentinel.domain.rules.counterpart_mismatch import check_counterpart_mismatch
from contract_sentinel.domain.rules.missing_field import check_missing_field
from contract_sentinel.domain.rules.nullability_mismatch import check_nullability_mismatch
from contract_sentinel.domain.rules.requirement_mismatch import check_requirement_mismatch
from contract_sentinel.domain.rules.structure_mismatch import check_structure_mismatch
from contract_sentinel.domain.rules.type_mismatch import check_type_mismatch
from contract_sentinel.domain.rules.undeclared_field import check_undeclared_field

if TYPE_CHECKING:
    from collections.abc import Callable

    from contract_sentinel.domain.rules.violation import Violation
    from contract_sentinel.domain.schema import ContractField, ContractSchema

    MatchedFieldRule = Callable[[str, ContractField, ContractField], Violation | None]


# Rules for a field declared by both sides. One-sided fields are checked in _validate_properties.
MATCHED_FIELD_RULES: list[MatchedFieldRule] = [
    check_type_mismatch,
    check_requirement_mismatch,
    check_nullability_mismatch,
    check_structure_mismatch,
    check_allowed_values_mismatch,
]


def validate_contract(schemas: list[ContractSchema]) -> ContractReport:
    """Validate a flat list of schemas for one topic and return a ContractReport.

    All schemas must belong to the same topic — callers are responsible for
    grouping by topic before calling. The topic is extracted from the first schema.
    Role-splitting is handled here rather than at the call site.
    """
    topic = schemas[0].topic
    producers = [schema for schema in schemas if schema.role is Role.PRODUCER]
    consumers = [schema for schema in schemas if schema.role is Role.CONSUMER]
    pairs = _validate_group(producers, consumers)
    return ContractReport(topic=topic, pairs=pairs)


def _validate_group(
    producers: list[ContractSchema],
    consumers: list[ContractSchema],
) -> list[PairViolations]:
    """Validate a whole group of producers and consumers for topic.

    If one side is missing, returns a single PairViolations carrying the counterpart
    warning (present side's ids joined, absent side set to None) and skips pairwise checks.
    Otherwise returns one PairViolations per producer x consumer combination.
    """
    counterpart_violation = check_counterpart_mismatch(producers, consumers)
    if counterpart_violation is not None:
        return [
            PairViolations(
                producer_id=", ".join(map(_schema_id, producers)) or None,
                consumer_id=", ".join(map(_schema_id, consumers)) or None,
                violations=[counterpart_violation],
            )
        ]

    return [
        PairViolations(
            producer_id=_schema_id(producer),
            consumer_id=_schema_id(consumer),
            violations=_validate_properties("", producer.payload, consumer.payload),
        )
        for producer, consumer in itertools.product(producers, consumers)
    ]


def _validate_properties(
    path: str, producer: ContractField, consumer: ContractField
) -> list[Violation]:
    """Compare the properties of two fixed-schema objects.

    Violations are collected in three passes: properties declared by both sides (in producer
    order), consumer-only properties (check_missing_field), then producer-only properties
    (check_undeclared_field against the consumer's unknown-field policy).
    """
    producer_fields = producer.fields or {}
    consumer_fields = consumer.fields or {}
    violations: list[Violation] = []

    for name, producer_field in producer_fields.items():
        if name in consumer_fields:
            violations.extend(
                _validate_field(_join(path, name), producer_field, consumer_fields[name])
            )

    for name, consumer_field in consumer_fields.items():
        if name in producer_fields:
            continue
        violation = check_missing_field(_join(path, name), consumer_field)
        if violation is not None:
            violations.append(violation)

    for name in producer_fields:
        if name in consumer_fields:
            continue
        violation = check_undeclared_field(_join(path, name), consumer.unknown)
        if violation is not None:
            violations.append(violation)

    return violations


def _validate_field(path: str, producer: ContractField, consumer: ContractField) -> list[Violation]:
    """Run the matched-field rules, then recurse into the structure both sides declare."""
    violations: list[Violation] = []
    for rule in MATCHED_FIELD_RULES:
        if (violation := rule(path, producer, consumer)) is not None:
            violations.append(violation)

    # A type mismatch is already reported; the sub-structures are not comparable.
    if producer.type != consumer.type:
        return violations

    if producer.fields is not None and consumer.fields is not None:
        violations.extend(_validate_properties(path, producer, consumer))
    if producer.items is not None and consumer.items is not None:
        violations.extend(_validate_field(f"{path}[]", producer.items, consumer.items))
    if producer.values is not None and consumer.values is not None:
        violations.extend(_validate_field(f"{path}{{}}", producer.values, consumer.values))
    # A consumer map validates every value it receives, so each property of a fixed-schema
    # producer object must satisfy the map's value schema.
    if producer.fields is not None and consumer.values is not None:
        for name, producer_field in producer.fields.items():
            violations.extend(_validate_field(_join(path, name), producer_field, consumer.values))

    return violations


def _join(path: str, name: str) -> str:
    return f"{path}.{name}" if path else name


def _schema_id(schema: ContractSchema) -> str:
    return f"{schema.repository}/{schema.class_name}"
