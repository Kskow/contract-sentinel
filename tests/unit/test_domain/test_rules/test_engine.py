from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest

from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.rules.engine import validate_contract
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import (
    ContractField,
    ContractSchema,
    FieldType,
    UnknownFieldBehaviour,
)
from tests.helpers import create_element, create_field, create_schema

_RULES_PATH = "contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES"


def _producer(
    fields: dict[str, ContractField] | None = None, repository: str = "producer-repo"
) -> ContractSchema:
    return create_schema(fields, role=Role.PRODUCER, repository=repository)


def _consumer(
    fields: dict[str, ContractField] | None = None,
    unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.FORBID,
    repository: str = "consumer-repo",
) -> ContractSchema:
    return create_schema(fields, role=Role.CONSUMER, unknown=unknown, repository=repository)


def _violation(field_path: str) -> Violation:
    return Violation(
        rule=RuleName.TYPE_MISMATCH,
        severity=Severity.CRITICAL,
        field_path=field_path,
        producer={},
        consumer={},
        message="",
    )


def _rules_and_paths(
    producer_fields: dict[str, ContractField],
    consumer_fields: dict[str, ContractField],
    consumer_unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.FORBID,
) -> list[tuple[RuleName, str]]:
    report = validate_contract(
        "orders", [_producer(producer_fields), _consumer(consumer_fields, unknown=consumer_unknown)]
    )
    return [(violation.rule, violation.field_path) for violation in report.pairs[0].violations]


class TestValidateContract:
    def test_pairs_every_producer_with_every_consumer(self) -> None:
        report = validate_contract(
            "orders",
            [
                _producer(repository="p1"),
                _consumer(repository="c1"),
                _consumer(repository="c2"),
            ],
        )

        assert [(pair.producer_id, pair.consumer_id) for pair in report.pairs] == [
            ("p1/OrderSchema", "c1/OrderSchema"),
            ("p1/OrderSchema", "c2/OrderSchema"),
        ]

    @pytest.mark.parametrize(
        ("schema", "producer_id", "consumer_id"),
        [
            (_producer(), "producer-repo/OrderSchema", None),
            (_consumer(), None, "consumer-repo/OrderSchema"),
        ],
    )
    def test_reports_only_a_counterpart_warning_when_one_side_is_missing(
        self, schema: ContractSchema, producer_id: str | None, consumer_id: str | None
    ) -> None:
        rule = MagicMock(return_value=None)

        with patch(_RULES_PATH, [rule]):
            report = validate_contract("orders", [schema])

        [pair] = report.pairs
        assert (pair.producer_id, pair.consumer_id) == (producer_id, consumer_id)
        assert [violation.rule for violation in pair.violations] == [RuleName.COUNTERPART_MISMATCH]
        rule.assert_not_called()

    def test_names_every_schema_of_the_present_side_in_the_counterpart_warning(self) -> None:
        producers = [_producer(repository="p1"), _producer(repository="p2")]

        report = validate_contract("orders", producers)

        [pair] = report.pairs
        assert (pair.producer_id, pair.consumer_id) == ("p1/OrderSchema, p2/OrderSchema", None)

    def test_returns_a_report_with_no_pairs_for_no_schemas(self) -> None:
        report = validate_contract("orders", [])

        assert (report.topic, report.pairs) == ("orders", [])

    def test_calls_every_rule_with_the_path_of_each_field_both_sides_declare(self) -> None:
        rules = [MagicMock(return_value=None), MagicMock(return_value=None)]
        producer_fields = {"id": create_field(), "name": create_field()}
        consumer_fields = {"id": create_field(), "name": create_field()}

        with patch(_RULES_PATH, rules):
            validate_contract("orders", [_producer(producer_fields), _consumer(consumer_fields)])

        for rule in rules:
            assert rule.call_args_list == [
                call("id", producer_fields["id"], consumer_fields["id"]),
                call("name", producer_fields["name"], consumer_fields["name"]),
            ]

    def test_does_not_call_rules_for_fields_declared_by_one_side_only(self) -> None:
        rule = MagicMock(return_value=None)
        producer = _producer({"sent": create_field()})
        consumer = _consumer({"read": create_field(is_required=False)}, UnknownFieldBehaviour.ALLOW)

        with patch(_RULES_PATH, [rule]):
            validate_contract("orders", [producer, consumer])

        rule.assert_not_called()

    def test_collects_rule_violations_in_field_order(self) -> None:
        rule = MagicMock(side_effect=[_violation("id"), None, _violation("name")])
        fields = {"id": create_field(), "email": create_field(), "name": create_field()}

        with patch(_RULES_PATH, [rule]):
            report = validate_contract("orders", [_producer(fields), _consumer(fields)])

        assert report.pairs[0].violations == [_violation("id"), _violation("name")]


class TestFieldPairing:
    @pytest.mark.parametrize(
        ("is_required", "expected"),
        [(True, [(RuleName.MISSING_FIELD, "email")]), (False, [])],
    )
    def test_consumer_only_field_is_missing_only_when_required(
        self, is_required: bool, expected: list[tuple[RuleName, str]]
    ) -> None:
        consumer_fields = {"email": create_field(is_required=is_required)}

        assert _rules_and_paths({}, consumer_fields) == expected

    @pytest.mark.parametrize(
        ("unknown", "expected"),
        [
            (UnknownFieldBehaviour.FORBID, [(RuleName.UNDECLARED_FIELD, "internal_id")]),
            (UnknownFieldBehaviour.IGNORE, []),
            (UnknownFieldBehaviour.ALLOW, []),
        ],
    )
    def test_producer_only_field_is_undeclared_only_when_consumer_forbids_unknowns(
        self, unknown: UnknownFieldBehaviour, expected: list[tuple[RuleName, str]]
    ) -> None:
        assert _rules_and_paths({"internal_id": create_field()}, {}, unknown) == expected

    def test_nested_field_paths_are_joined_with_dots(self) -> None:
        def address(lat_type: FieldType) -> ContractField:
            location = create_field(FieldType.OBJECT, fields={"lat": create_field(lat_type)})
            return create_field(FieldType.OBJECT, fields={"location": location})

        assert _rules_and_paths(
            {"address": address(FieldType.STRING)}, {"address": address(FieldType.NUMBER)}
        ) == [(RuleName.TYPE_MISMATCH, "address.location.lat")]

    def test_does_not_recurse_when_field_types_differ(self) -> None:
        producer = create_field(FieldType.OBJECT, fields={"id": create_field()})
        consumer = create_field(FieldType.ARRAY, items=create_element())

        assert _rules_and_paths({"data": producer}, {"data": consumer}) == [
            (RuleName.TYPE_MISMATCH, "data")
        ]

    def test_fixed_object_producer_satisfies_open_map_consumer(self) -> None:
        producer = create_field(FieldType.OBJECT, fields={"id": create_field()})

        assert _rules_and_paths({"data": producer}, {"data": create_field(FieldType.OBJECT)}) == []

    def test_open_map_producer_fails_fixed_object_consumer(self) -> None:
        consumer = create_field(FieldType.OBJECT, fields={"id": create_field()})

        assert _rules_and_paths({"data": create_field(FieldType.OBJECT)}, {"data": consumer}) == [
            (RuleName.STRUCTURE_MISMATCH, "data")
        ]


class TestNestedStructures:
    def test_map_of_objects_producer_against_fixed_object_consumer_is_a_structure_mismatch(
        self,
    ) -> None:
        item = {"count": create_field(FieldType.INTEGER)}
        producer = create_field(
            FieldType.OBJECT, values=create_element(FieldType.OBJECT, fields=item)
        )
        consumer = create_field(FieldType.OBJECT, fields=item)

        assert _rules_and_paths({"inventory": producer}, {"inventory": consumer}) == [
            (RuleName.STRUCTURE_MISMATCH, "inventory")
        ]

    def test_array_item_types_are_compared_at_every_depth(self) -> None:
        producer = create_field(
            FieldType.ARRAY,
            items=create_element(FieldType.ARRAY, items=create_element(FieldType.INTEGER)),
        )
        consumer = create_field(
            FieldType.ARRAY,
            items=create_element(FieldType.ARRAY, items=create_element(FieldType.STRING)),
        )

        assert _rules_and_paths({"matrix": producer}, {"matrix": consumer}) == [
            (RuleName.TYPE_MISMATCH, "matrix[][]")
        ]

    def test_array_item_allowed_values_and_nullability_are_compared(self) -> None:
        producer = create_field(
            FieldType.ARRAY, items=create_element(allowed_values=["RED", "PINK"], is_nullable=True)
        )
        consumer = create_field(FieldType.ARRAY, items=create_element(allowed_values=["RED"]))

        assert _rules_and_paths({"colors": producer}, {"colors": consumer}) == [
            (RuleName.NULLABILITY_MISMATCH, "colors[]"),
            (RuleName.ALLOWED_VALUES_MISMATCH, "colors[]"),
        ]

    def test_array_of_objects_paths_include_item_marker(self) -> None:
        def tags(label_type: FieldType) -> ContractField:
            item = create_element(FieldType.OBJECT, fields={"label": create_field(label_type)})
            return create_field(FieldType.ARRAY, items=item)

        assert _rules_and_paths(
            {"tags": tags(FieldType.INTEGER)}, {"tags": tags(FieldType.STRING)}
        ) == [(RuleName.TYPE_MISMATCH, "tags[].label")]

    def test_map_values_are_compared(self) -> None:
        producer = create_field(FieldType.OBJECT, values=create_element(FieldType.NUMBER))
        consumer = create_field(FieldType.OBJECT, values=create_element(FieldType.INTEGER))

        assert _rules_and_paths({"scores": producer}, {"scores": consumer}) == [
            (RuleName.TYPE_MISMATCH, "scores{}")
        ]

    def test_fixed_object_producer_properties_must_satisfy_consumer_map_values(self) -> None:
        producer = create_field(
            FieldType.OBJECT,
            fields={"en": create_field(FieldType.STRING), "count": create_field(FieldType.INTEGER)},
        )
        consumer = create_field(FieldType.OBJECT, values=create_element(FieldType.STRING))

        assert _rules_and_paths({"labels": producer}, {"labels": consumer}) == [
            (RuleName.TYPE_MISMATCH, "labels.count")
        ]
