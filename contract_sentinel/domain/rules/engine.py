from __future__ import annotations

import dataclasses
import itertools
from typing import TYPE_CHECKING

from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.report import ContractReport, PairViolations
from contract_sentinel.domain.rules.counterpart_mismatch import CounterpartMismatchRule
from contract_sentinel.domain.rules.metadata_mismatch import MetadataMismatchRule
from contract_sentinel.domain.rules.missing_field import MissingFieldRule
from contract_sentinel.domain.rules.nullability_mismatch import NullabilityMismatchRule
from contract_sentinel.domain.rules.requirement_mismatch import RequirementMismatchRule
from contract_sentinel.domain.rules.structure_mismatch import StructureMismatchRule
from contract_sentinel.domain.rules.type_mismatch import TypeMismatchRule
from contract_sentinel.domain.rules.undeclared_field import UndeclaredFieldRule

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.rule import Rule
    from contract_sentinel.domain.rules.violation import Violation
    from contract_sentinel.domain.schema import ContractField, ContractSchema


MATCHED_FIELD_RULES: list[Rule] = [
    TypeMismatchRule(),
    RequirementMismatchRule(),
    NullabilityMismatchRule(),
    StructureMismatchRule(),
    MetadataMismatchRule(),
]
MISSING_FIELD_RULE = MissingFieldRule()
UNDECLARED_FIELD_RULE = UndeclaredFieldRule()


def validate_contract(schemas: list[ContractSchema]) -> ContractReport:
    """Validate a flat list of schemas for one topic and return a ContractReport.

    All schemas must belong to the same topic — callers are responsible for
    grouping by topic before calling. The topic is extracted from the first schema.
    Role-splitting is handled here rather than at the call site.
    """
    topic = schemas[0].topic
    producers = [schema for schema in schemas if schema.role == Role.PRODUCER.value]
    consumers = [schema for schema in schemas if schema.role == Role.CONSUMER.value]
    pairs = _validate_group(producers, consumers)
    return ContractReport(topic=topic, pairs=pairs)


def _validate_group(
    producers: list[ContractSchema],
    consumers: list[ContractSchema],
) -> list[PairViolations]:
    """Validate a whole group of producers and consumers for topic.

    If one side is missing, returns a single PairViolations carrying the counterpart
    warning (absent side set to None) and skips pairwise checks. Otherwise returns one
    PairViolations per producer x consumer combination.
    """
    if counterpart_violations := CounterpartMismatchRule().check(producers, consumers):
        return [
            PairViolations(
                producer_id=_schema_id(producers[0]) if producers else None,
                consumer_id=_schema_id(consumers[0]) if consumers else None,
                violations=counterpart_violations,
            )
        ]

    return [
        PairViolations(
            producer_id=_schema_id(producer),
            consumer_id=_schema_id(consumer),
            violations=_validate_pair(producer, consumer),
        )
        for producer, consumer in itertools.product(producers, consumers)
    ]


def _validate_pair(
    producer: ContractSchema | ContractField,
    consumer: ContractSchema | ContractField,
) -> list[Violation]:
    """Run all rules against every field in one (producer, consumer) scope.

    Accepts either ``ContractSchema`` (root level) or ``ContractField`` (nested level) —
    both expose ``.fields`` and ``.unknown`` so the algorithm is identical at every depth.

    Violations are collected in three passes: fields declared by both sides (in producer
    order), consumer-only fields (MissingFieldRule), then producer-only fields
    (UndeclaredFieldRule against the consumer's unknown-field policy).
    """
    producer_fields = {field.name: field for field in producer.fields or []}
    consumer_fields = {field.name: field for field in consumer.fields or []}
    violations: list[Violation] = []

    for name, producer_field in producer_fields.items():
        if name in consumer_fields:
            violations.extend(_validate_matched_field(producer_field, consumer_fields[name]))

    for name, consumer_field in consumer_fields.items():
        if name not in producer_fields:
            violations.extend(MISSING_FIELD_RULE.check(consumer_field))

    for name, producer_field in producer_fields.items():
        if name not in consumer_fields:
            violations.extend(UNDECLARED_FIELD_RULE.check(producer_field, consumer.unknown))

    return violations


def _validate_matched_field(
    producer_field: ContractField, consumer_field: ContractField
) -> list[Violation]:
    """Run the matched-field rules, then recurse into sub-fields declared by both sides.

    Nested violation paths are prefixed with the parent field name
    (e.g. ``"street"`` becomes ``"address.street"``).
    """
    violations: list[Violation] = []
    for rule in MATCHED_FIELD_RULES:
        violations.extend(rule.check(producer_field, consumer_field))

    if (
        producer_field.type == consumer_field.type
        and producer_field.fields is not None
        and consumer_field.fields is not None
    ):
        for nested_violation in _validate_pair(producer_field, consumer_field):
            violations.append(_with_path_prefix(nested_violation, producer_field.name))

    return violations


def _schema_id(schema: ContractSchema) -> str:
    return f"{schema.repository}/{schema.class_name}"


def _with_path_prefix(violation: Violation, prefix: str) -> Violation:
    """Clone a Violation with its field_path (and message) prefixed by a parent field name."""
    new_path = f"{prefix}.{violation.field_path}"
    new_message = violation.message.replace(f"'{violation.field_path}'", f"'{new_path}'", 1)
    return dataclasses.replace(violation, field_path=new_path, message=new_message)
