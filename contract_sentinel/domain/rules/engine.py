from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.report import ContractReport, PairViolations
from contract_sentinel.domain.rules.allowed_values_mismatch import check_allowed_values_mismatch
from contract_sentinel.domain.rules.counterpart_mismatch import check_counterpart_mismatch
from contract_sentinel.domain.rules.format_mismatch import check_format_mismatch
from contract_sentinel.domain.rules.missing_field import check_missing_field
from contract_sentinel.domain.rules.nullability_mismatch import check_nullability_mismatch
from contract_sentinel.domain.rules.requirement_mismatch import check_requirement_mismatch
from contract_sentinel.domain.rules.structure_mismatch import check_structure_mismatch
from contract_sentinel.domain.rules.type_mismatch import check_type_mismatch
from contract_sentinel.domain.rules.undeclared_field import check_undeclared_field
from contract_sentinel.domain.rules.violation import Violation
from contract_sentinel.domain.schema import ContractField, ContractSchema

# Rules for a field declared by both sides.
MATCHED_FIELD_RULES = [
    check_type_mismatch,
    check_requirement_mismatch,
    check_nullability_mismatch,
    check_structure_mismatch,
    check_allowed_values_mismatch,
    check_format_mismatch,
]


def validate_contract(topic: str, schemas: list[ContractSchema]) -> ContractReport:
    """Compare every producer of *topic* with every consumer of it."""
    producers = [schema for schema in schemas if schema.role is Role.PRODUCER]
    consumers = [schema for schema in schemas if schema.role is Role.CONSUMER]

    counterpart_violation = check_counterpart_mismatch(producers, consumers)
    if counterpart_violation is not None:
        present_ids = ", ".join([_schema_id(schema) for schema in schemas])
        pair = PairViolations(
            producer_id=present_ids if producers else None,
            consumer_id=present_ids if consumers else None,
            violations=[counterpart_violation],
        )
        return ContractReport(topic, [pair])

    pairs = []
    for producer in producers:
        for consumer in consumers:
            violations = _compare_properties("", producer.payload, consumer.payload)
            pairs.append(PairViolations(_schema_id(producer), _schema_id(consumer), violations))
    return ContractReport(topic, pairs)


def _compare_properties(
    path: str, producer: ContractField, consumer: ContractField
) -> list[Violation]:
    """Compare the properties of two fixed-schema objects."""
    producer_fields = producer.fields or {}
    consumer_fields = consumer.fields or {}
    violations = []

    for name, producer_field in producer_fields.items():
        field_path = _join(path, name)
        if name in consumer_fields:
            violations += _compare_field(field_path, producer_field, consumer_fields[name])
        else:
            violations.append(check_undeclared_field(field_path, consumer.unknown))

    for name, consumer_field in consumer_fields.items():
        if name not in producer_fields:
            violations.append(check_missing_field(_join(path, name), consumer_field))

    return [violation for violation in violations if violation is not None]


def _compare_field(path: str, producer: ContractField, consumer: ContractField) -> list[Violation]:
    """Run the rules on a field both sides declare, then on everything nested in it."""
    results = [rule(path, producer, consumer) for rule in MATCHED_FIELD_RULES]
    violations = [violation for violation in results if violation is not None]

    if producer.fields is not None and consumer.fields is not None:
        violations += _compare_properties(path, producer, consumer)
    if producer.items is not None and consumer.items is not None:
        violations += _compare_field(f"{path}[]", producer.items, consumer.items)
    if producer.values is not None and consumer.values is not None:
        violations += _compare_field(f"{path}{{}}", producer.values, consumer.values)
    # A consumer's map validates every value, so each producer property must fit its value schema.
    if producer.fields is not None and consumer.values is not None:
        for name, producer_field in producer.fields.items():
            violations += _compare_field(_join(path, name), producer_field, consumer.values)

    return violations


def _join(path: str, name: str) -> str:
    return f"{path}.{name}" if path else name


def _schema_id(schema: ContractSchema) -> str:
    return f"{schema.repository}/{schema.class_name}"
