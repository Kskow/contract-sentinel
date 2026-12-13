from __future__ import annotations

from unittest.mock import MagicMock, patch

from contract_sentinel.domain.rules.engine import validate_contract
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Violation
from contract_sentinel.domain.schema import ContractField, ContractSchema, UnknownFieldBehaviour
from tests.unit.helpers import create_element, create_field, create_schema


def _violation(field_path: str = "field") -> Violation:
    return Violation(
        rule=RuleName.TYPE_MISMATCH,
        severity="CRITICAL",
        field_path=field_path,
        producer={},
        consumer={},
        message=f"Field '{field_path}' test violation.",
    )


def _producer(
    fields_list: list[ContractField],
    unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.FORBID,
    repository: str = "producer-repo",
) -> ContractSchema:
    return create_schema(fields_list, role="producer", unknown=unknown, repository=repository)


def _consumer(
    fields_list: list[ContractField],
    unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.FORBID,
    repository: str = "consumer-repo",
) -> ContractSchema:
    return create_schema(fields_list, role="consumer", unknown=unknown, repository=repository)


def _mock_rule(return_value: list[Violation] | None = None) -> MagicMock:
    rule = MagicMock()
    rule.check.return_value = return_value if return_value is not None else []
    return rule


class TestValidateContract:
    def test_splits_mixed_list_by_role_before_validating(self) -> None:
        result = validate_contract(
            [
                _producer([create_field(name="id", type="string")]),
                _consumer([create_field(name="id", type="string")]),
            ]
        )

        assert result.to_dict() == {
            "topic": "orders",
            "status": "PASSED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [],
                }
            ],
        }

    def test_returns_counterpart_violation_when_producer_has_no_consumer(self) -> None:
        rule = _mock_rule()

        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule]):
            result = validate_contract([_producer([create_field(name="id", type="string")])])

        assert result.to_dict() == {
            "topic": "orders",
            "status": "PASSED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": None,
                    "violations": [
                        {
                            "rule": "COUNTERPART_MISMATCH",
                            "severity": "WARNING",
                            "field_path": "",
                            "producer": {},
                            "consumer": {},
                            "message": "Topic 'orders' has 1 producer(s) but no matching consumer.",
                        }
                    ],
                }
            ],
        }
        assert rule.check.call_count == 0

    def test_returns_counterpart_violation_when_consumer_has_no_producer(self) -> None:
        rule = _mock_rule()

        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule]):
            result = validate_contract([_consumer([create_field(name="id", type="string")])])

        assert result.to_dict() == {
            "topic": "orders",
            "status": "PASSED",
            "pairs": [
                {
                    "producer_id": None,
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [
                        {
                            "rule": "COUNTERPART_MISMATCH",
                            "severity": "WARNING",
                            "field_path": "",
                            "producer": {},
                            "consumer": {},
                            "message": "Topic 'orders' has 1 consumer(s) but no matching producer.",
                        }
                    ],
                }
            ],
        }
        assert rule.check.call_count == 0

    def test_runs_pairwise_validation_for_every_producer_consumer_combination(self) -> None:
        p1 = _producer([create_field(name="id", type="string")], repository="p1-repo")
        c1 = _consumer([create_field(name="id", type="string")], repository="c1-repo")
        c2 = _consumer([create_field(name="id", type="string")], repository="c2-repo")

        rule = _mock_rule()
        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule]):
            validate_contract([p1, c1, c2])

        assert rule.check.call_count == 2

    def test_every_rule_is_called_for_a_matched_field(self) -> None:
        rule_a = _mock_rule()
        rule_b = _mock_rule()
        p_field = create_field(name="id", type="string")
        c_field = create_field(name="id", type="string")

        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule_a, rule_b]):
            validate_contract([_producer([p_field]), _consumer([c_field])])

        rule_a.check.assert_called_once_with(p_field, c_field)
        rule_b.check.assert_called_once_with(p_field, c_field)

    def test_every_rule_is_called_for_each_field_independently(self) -> None:
        rule = _mock_rule()
        p_id = create_field(name="id", type="string")
        p_name = create_field(name="name", type="string")
        c_id = create_field(name="id", type="string")
        c_name = create_field(name="name", type="string")

        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule]):
            validate_contract([_producer([p_id, p_name]), _consumer([c_id, c_name])])

        assert rule.check.call_count == 2
        rule.check.assert_any_call(p_id, c_id)
        rule.check.assert_any_call(p_name, c_name)

    def test_matched_field_rules_are_not_called_for_consumer_only_field(self) -> None:
        rule = _mock_rule()
        c_field = create_field(name="extra", type="string", is_required=False)

        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule]):
            validate_contract([_producer([]), _consumer([c_field])])

        rule.check.assert_not_called()

    def test_matched_field_rules_are_not_called_for_producer_only_field(self) -> None:
        rule = _mock_rule()
        p_field = create_field(name="extra", type="string")

        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule]):
            validate_contract(
                [_producer([p_field]), _consumer([], unknown=UnknownFieldBehaviour.IGNORE)]
            )

        rule.check.assert_not_called()

    def test_fires_missing_field_when_consumer_requires_field_absent_from_producer(self) -> None:
        result = validate_contract(
            [_producer([]), _consumer([create_field(name="email", type="string")])]
        )

        assert [violation.rule for violation in result.pairs[0].violations] == [
            RuleName.MISSING_FIELD
        ]

    def test_violations_from_rules_are_collected_and_returned(self) -> None:
        violation = _violation("id")
        rule = _mock_rule(return_value=[violation])

        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule]):
            result = validate_contract(
                [
                    _producer([create_field(name="id", type="string")]),
                    _consumer([create_field(name="id", type="string")]),
                ]
            )

        assert result.to_dict() == {
            "topic": "orders",
            "status": "FAILED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [violation.to_dict()],
                }
            ],
        }

    def test_violations_from_multiple_fields_are_aggregated(self) -> None:
        v1 = _violation("id")
        v2 = _violation("name")
        rule = _mock_rule()
        rule.check.side_effect = [[v1], [v2]]

        with patch("contract_sentinel.domain.rules.engine.MATCHED_FIELD_RULES", [rule]):
            result = validate_contract(
                [
                    _producer([create_field(name="id", type="string"), create_field(name="name")]),
                    _consumer([create_field(name="id", type="string"), create_field(name="name")]),
                ]
            )

        assert result.to_dict() == {
            "topic": "orders",
            "status": "FAILED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [v1.to_dict(), v2.to_dict()],
                }
            ],
        }

    def test_violation_path_is_prefixed_at_depth_1(self) -> None:
        producer = _producer(
            [
                create_field(
                    name="address",
                    type="object",
                    fields=[create_field(name="lat", type="string")],
                    unknown=UnknownFieldBehaviour.FORBID,
                )
            ]
        )
        consumer = _consumer(
            [
                create_field(
                    name="address",
                    type="object",
                    fields=[create_field(name="lat", type="number")],
                    unknown=UnknownFieldBehaviour.FORBID,
                )
            ]
        )

        result = validate_contract([producer, consumer])

        assert result.to_dict() == {
            "topic": "orders",
            "status": "FAILED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [
                        {
                            "rule": "TYPE_MISMATCH",
                            "severity": "CRITICAL",
                            "field_path": "address.lat",
                            "producer": {"type": "string"},
                            "consumer": {"type": "number"},
                            "message": (
                                "Field 'address.lat' is a 'string' in Producer"
                                " but Consumer expects a 'number'."
                            ),
                        }
                    ],
                }
            ],
        }

    def test_violation_path_is_prefixed_at_depth_2(self) -> None:
        producer = _producer(
            [
                create_field(
                    name="address",
                    type="object",
                    fields=[
                        create_field(
                            name="location",
                            type="object",
                            fields=[create_field(name="lat", type="string")],
                            unknown=UnknownFieldBehaviour.FORBID,
                        )
                    ],
                    unknown=UnknownFieldBehaviour.FORBID,
                )
            ]
        )
        consumer = _consumer(
            [
                create_field(
                    name="address",
                    type="object",
                    fields=[
                        create_field(
                            name="location",
                            type="object",
                            fields=[create_field(name="lat", type="number")],
                            unknown=UnknownFieldBehaviour.FORBID,
                        )
                    ],
                    unknown=UnknownFieldBehaviour.FORBID,
                )
            ]
        )

        result = validate_contract([producer, consumer])

        assert result.to_dict() == {
            "topic": "orders",
            "status": "FAILED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [
                        {
                            "rule": "TYPE_MISMATCH",
                            "severity": "CRITICAL",
                            "field_path": "address.location.lat",
                            "producer": {"type": "string"},
                            "consumer": {"type": "number"},
                            "message": (
                                "Field 'address.location.lat' is a 'string' in Producer"
                                " but Consumer expects a 'number'."
                            ),
                        }
                    ],
                }
            ],
        }

    def test_skips_recursion_when_field_types_differ(self) -> None:
        producer = _producer(
            [
                create_field(
                    name="data",
                    type="object",
                    fields=[create_field(name="id", type="string")],
                    unknown=UnknownFieldBehaviour.FORBID,
                )
            ]
        )
        consumer = _consumer([create_field(name="data", type="array")])

        result = validate_contract([producer, consumer])

        assert result.to_dict() == {
            "topic": "orders",
            "status": "FAILED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [
                        {
                            "rule": "TYPE_MISMATCH",
                            "severity": "CRITICAL",
                            "field_path": "data",
                            "producer": {"type": "object"},
                            "consumer": {"type": "array"},
                            "message": (
                                "Field 'data' is a 'object' in Producer"
                                " but Consumer expects a 'array'."
                            ),
                        }
                    ],
                }
            ],
        }

    def test_skips_recursion_when_one_side_has_no_sub_fields(self) -> None:
        producer = _producer(
            [
                create_field(
                    name="data",
                    type="object",
                    fields=[create_field(name="id", type="string")],
                    unknown=UnknownFieldBehaviour.FORBID,
                )
            ]
        )
        consumer = _consumer([create_field(name="data", type="object")])

        result = validate_contract([producer, consumer])

        assert result.to_dict() == {
            "topic": "orders",
            "status": "PASSED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [],
                }
            ],
        }

    def test_fires_when_producer_only_field_and_consumer_forbids_unknowns(self) -> None:
        producer = _producer(
            [create_field(name="internal_id", type="string")],
            unknown=UnknownFieldBehaviour.FORBID,
        )
        consumer = _consumer([], unknown=UnknownFieldBehaviour.FORBID)

        result = validate_contract([producer, consumer])

        assert result.to_dict() == {
            "topic": "orders",
            "status": "FAILED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [
                        {
                            "rule": "UNDECLARED_FIELD",
                            "severity": "CRITICAL",
                            "field_path": "internal_id",
                            "producer": {"exists": True},
                            "consumer": {"exists": False, "unknown": "forbid"},
                            "message": (
                                "Field 'internal_id' is sent by Producer but is not declared"
                                " in Consumer (unknown=forbid)."
                            ),
                        }
                    ],
                }
            ],
        }

    def test_silent_when_consumer_ignores_unknowns(self) -> None:
        result = validate_contract(
            [
                _producer([create_field(name="internal_id", type="string")]),
                _consumer([], unknown=UnknownFieldBehaviour.IGNORE),
            ]
        )

        assert result.to_dict() == {
            "topic": "orders",
            "status": "PASSED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [],
                }
            ],
        }

    def test_silent_when_consumer_allows_unknowns(self) -> None:
        result = validate_contract(
            [
                _producer([create_field(name="internal_id", type="string")]),
                _consumer([], unknown=UnknownFieldBehaviour.ALLOW),
            ]
        )

        assert result.to_dict() == {
            "topic": "orders",
            "status": "PASSED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [],
                }
            ],
        }

    def test_fires_structure_mismatch_when_producer_open_map_and_consumer_fixed_schema(
        self,
    ) -> None:
        producer = _producer([create_field(name="payload", type="object", fields=None)])
        consumer = _consumer(
            [
                create_field(
                    name="payload",
                    type="object",
                    fields=[create_field(name="id", type="string")],
                    unknown=UnknownFieldBehaviour.FORBID,
                )
            ]
        )

        result = validate_contract([producer, consumer])

        assert result.to_dict() == {
            "topic": "orders",
            "status": "FAILED",
            "pairs": [
                {
                    "producer_id": "producer-repo/OrderSchema",
                    "consumer_id": "consumer-repo/OrderSchema",
                    "violations": [
                        {
                            "rule": "STRUCTURE_MISMATCH",
                            "severity": "CRITICAL",
                            "field_path": "payload",
                            "producer": {"structure": "open_map"},
                            "consumer": {"structure": "fixed_schema"},
                            "message": (
                                "Field 'payload' is an open map in Producer"
                                " but Consumer expects a fixed-schema object."
                            ),
                        }
                    ],
                }
            ],
        }


def _violation_paths(producer_field: ContractField, consumer_field: ContractField) -> list:
    report = validate_contract([_producer([producer_field]), _consumer([consumer_field])])
    return [(violation.rule, violation.field_path) for violation in report.pairs[0].violations]


class TestNestedStructures:
    def test_map_of_objects_producer_against_fixed_object_consumer_is_a_structure_mismatch(
        self,
    ) -> None:
        item = [create_field("count", "integer")]
        producer = create_field(
            "inventory", "object", values=create_element("object", name="{}", fields=item)
        )
        consumer = create_field("inventory", "object", fields=item)

        assert _violation_paths(producer, consumer) == [(RuleName.STRUCTURE_MISMATCH, "inventory")]

    def test_array_item_types_are_compared_at_every_depth(self) -> None:
        producer = create_field(
            "matrix", "array", items=create_element("array", items=create_element("integer"))
        )
        consumer = create_field(
            "matrix", "array", items=create_element("array", items=create_element("string"))
        )

        assert _violation_paths(producer, consumer) == [(RuleName.TYPE_MISMATCH, "matrix[][]")]

    def test_array_item_allowed_values_and_nullability_are_compared(self) -> None:
        producer = create_field(
            "colors",
            "array",
            items=create_element(allowed_values=["RED", "PINK"], is_nullable=True),
        )
        consumer = create_field("colors", "array", items=create_element(allowed_values=["RED"]))

        assert _violation_paths(producer, consumer) == [
            (RuleName.NULLABILITY_MISMATCH, "colors[]"),
            (RuleName.ALLOWED_VALUES_MISMATCH, "colors[]"),
        ]

    def test_array_of_objects_paths_include_item_marker(self) -> None:
        producer = create_field(
            "tags",
            "array",
            items=create_element("object", fields=[create_field("label", "integer")]),
        )
        consumer = create_field(
            "tags",
            "array",
            items=create_element("object", fields=[create_field("label", "string")]),
        )

        assert _violation_paths(producer, consumer) == [(RuleName.TYPE_MISMATCH, "tags[].label")]

    def test_map_values_are_compared(self) -> None:
        producer = create_field("scores", "object", values=create_element("number", name="{}"))
        consumer = create_field("scores", "object", values=create_element("integer", name="{}"))

        assert _violation_paths(producer, consumer) == [(RuleName.TYPE_MISMATCH, "scores{}")]

    def test_fixed_object_producer_properties_must_satisfy_consumer_map_values(self) -> None:
        producer = create_field(
            "labels",
            "object",
            fields=[create_field("en", "string"), create_field("count", "integer")],
        )
        consumer = create_field("labels", "object", values=create_element("string", name="{}"))

        assert _violation_paths(producer, consumer) == [(RuleName.TYPE_MISMATCH, "labels.count")]
