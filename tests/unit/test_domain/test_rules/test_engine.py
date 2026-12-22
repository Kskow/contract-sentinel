import pytest

from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.rules.engine import validate_contract
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.schema import (
    ContractField,
    FieldType,
    TemporalFormat,
    TemporalKind,
    UnknownFieldBehaviour,
)
from tests.helpers import create_schema

_STRING = ContractField(FieldType.STRING)
_INTEGER = ContractField(FieldType.INTEGER)


def _object(**fields: ContractField) -> ContractField:
    return ContractField(FieldType.OBJECT, fields=fields)


def _validate(
    producer_fields: dict[str, ContractField],
    consumer_fields: dict[str, ContractField],
    unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.FORBID,
) -> list[tuple[RuleName, str]]:
    """Return the rule and field path of every violation between two schemas."""
    producer = create_schema(producer_fields)
    consumer = create_schema(consumer_fields, role=Role.CONSUMER, unknown=unknown)
    [pair] = validate_contract("orders", [producer, consumer]).pairs
    return [(violation.rule, violation.field_path) for violation in pair.violations]


class TestPairing:
    def test_pairs_every_producer_with_every_consumer(self) -> None:
        report = validate_contract(
            "orders",
            [
                create_schema(repository="producer"),
                create_schema(repository="consumer-1", role=Role.CONSUMER),
                create_schema(repository="consumer-2", role=Role.CONSUMER),
            ],
        )

        assert [(pair.producer_id, pair.consumer_id) for pair in report.pairs] == [
            ("producer/OrderSchema", "consumer-1/OrderSchema"),
            ("producer/OrderSchema", "consumer-2/OrderSchema"),
        ]

    def test_reports_one_warning_for_all_producers_without_a_consumer(self) -> None:
        producers = [create_schema(repository="svc-a"), create_schema(repository="svc-b")]

        [pair] = validate_contract("orders", producers).pairs

        assert pair.producer_id == "svc-a/OrderSchema, svc-b/OrderSchema"
        assert pair.consumer_id is None
        assert [violation.rule for violation in pair.violations] == [RuleName.COUNTERPART_MISMATCH]

    def test_reports_a_consumer_without_a_producer(self) -> None:
        consumer = create_schema(role=Role.CONSUMER)

        [pair] = validate_contract("orders", [consumer]).pairs

        assert (pair.producer_id, pair.consumer_id) == (None, "test-repo/OrderSchema")

    def test_reports_no_pairs_without_schemas(self) -> None:
        assert validate_contract("orders", []).pairs == []


class TestFieldRules:
    @pytest.mark.parametrize(
        ("producer", "consumer", "rule"),
        [
            (_STRING, _INTEGER, RuleName.TYPE_MISMATCH),
            (
                _STRING,
                ContractField(FieldType.STRING, is_required=True),
                RuleName.REQUIREMENT_MISMATCH,
            ),
            (
                ContractField(FieldType.STRING, is_nullable=True),
                _STRING,
                RuleName.NULLABILITY_MISMATCH,
            ),
            (
                ContractField(FieldType.OBJECT),
                _object(id=ContractField(FieldType.STRING, is_required=True)),
                RuleName.STRUCTURE_MISMATCH,
            ),
            (
                _STRING,
                ContractField(FieldType.STRING, allowed_values=["a"]),
                RuleName.ALLOWED_VALUES_MISMATCH,
            ),
            (
                ContractField(FieldType.STRING, temporal=TemporalFormat(TemporalKind.DATE, "iso")),
                ContractField(FieldType.STRING, temporal=TemporalFormat(TemporalKind.TIME, "iso")),
                RuleName.FORMAT_MISMATCH,
            ),
        ],
    )
    def test_runs_every_rule_on_a_field_both_sides_declare(
        self, producer: ContractField, consumer: ContractField, rule: RuleName
    ) -> None:
        assert _validate({"value": producer}, {"value": consumer}) == [(rule, "value")]

    def test_reports_a_required_field_only_consumer_declares(self) -> None:
        consumer_fields = {"email": ContractField(FieldType.STRING, is_required=True)}

        assert _validate({}, consumer_fields) == [(RuleName.MISSING_FIELD, "email")]

    def test_reports_a_field_only_producer_declares(self) -> None:
        assert _validate({"email": _STRING}, {}) == [(RuleName.UNDECLARED_FIELD, "email")]

    def test_accepts_a_field_only_producer_declares_when_consumer_ignores_unknowns(self) -> None:
        assert _validate({"email": _STRING}, {}, UnknownFieldBehaviour.IGNORE) == []


class TestNestedFields:
    def test_compares_the_properties_of_nested_objects(self) -> None:
        producer = _object(location=_object(latitude=_STRING))
        consumer = _object(location=_object(latitude=_INTEGER))

        assert _validate({"address": producer}, {"address": consumer}) == [
            (RuleName.TYPE_MISMATCH, "address.location.latitude")
        ]

    def test_compares_the_items_of_arrays(self) -> None:
        producer = ContractField(FieldType.ARRAY, items=_object(label=_STRING))
        consumer = ContractField(FieldType.ARRAY, items=_object(label=_INTEGER))

        assert _validate({"tags": producer}, {"tags": consumer}) == [
            (RuleName.TYPE_MISMATCH, "tags[].label")
        ]

    def test_compares_the_values_of_maps(self) -> None:
        producer = ContractField(FieldType.OBJECT, values=_STRING)
        consumer = ContractField(FieldType.OBJECT, values=_INTEGER)

        assert _validate({"scores": producer}, {"scores": consumer}) == [
            (RuleName.TYPE_MISMATCH, "scores{}")
        ]

    def test_compares_every_producer_property_with_the_values_of_a_consumer_map(self) -> None:
        producer = _object(en=_STRING, count=_INTEGER)
        consumer = ContractField(FieldType.OBJECT, values=_STRING)

        assert _validate({"labels": producer}, {"labels": consumer}) == [
            (RuleName.TYPE_MISMATCH, "labels.count")
        ]

    def test_an_open_map_accepts_any_object(self) -> None:
        open_map = ContractField(FieldType.OBJECT)

        assert _validate({"labels": _object(en=_STRING)}, {"labels": open_map}) == []

    @pytest.mark.parametrize(
        ("producer", "consumer"),
        [
            (_object(id=_STRING), ContractField(FieldType.ARRAY, items=_STRING)),
            (ContractField(FieldType.ARRAY, items=_STRING), _object(id=_STRING)),
            (ContractField(FieldType.OBJECT, values=_STRING), _STRING),
        ],
    )
    def test_does_not_compare_nested_fields_when_types_differ(
        self, producer: ContractField, consumer: ContractField
    ) -> None:
        assert _validate({"data": producer}, {"data": consumer}) == [
            (RuleName.TYPE_MISMATCH, "data")
        ]
