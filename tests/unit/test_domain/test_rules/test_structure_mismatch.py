import pytest

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.structure_mismatch import check_structure_mismatch
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractField, FieldType
from tests.helpers import create_element, create_field

_OPEN_MAP = create_field(FieldType.OBJECT)
_TYPED_MAP = create_field(FieldType.OBJECT, values=create_element(FieldType.INTEGER))
_FIXED_SCHEMA = create_field(FieldType.OBJECT, fields={"id": create_field()})


class TestStructureMismatch:
    def test_returns_violation_when_producer_is_open_map_and_consumer_has_fixed_schema(
        self,
    ) -> None:
        violation = check_structure_mismatch("payload", _OPEN_MAP, _FIXED_SCHEMA)

        assert violation == Violation(
            rule=RuleName.STRUCTURE_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="payload",
            producer={"structure": "open_map"},
            consumer={"structure": "fixed_schema"},
            message=(
                "Field 'payload' is an open map in Producer"
                " but Consumer expects a fixed-schema object."
            ),
            producer_fix="Change field 'payload' to a fixed-schema object.",
            consumer_fix="Change field 'payload' to an open map.",
        )

    @pytest.mark.parametrize(
        ("producer", "consumer", "producer_shape", "consumer_shape"),
        [
            (_TYPED_MAP, _FIXED_SCHEMA, "typed_map", "fixed_schema"),
            (_OPEN_MAP, _TYPED_MAP, "open_map", "typed_map"),
        ],
    )
    def test_returns_violation_when_producer_is_less_constrained_than_consumer(
        self,
        producer: ContractField,
        consumer: ContractField,
        producer_shape: str,
        consumer_shape: str,
    ) -> None:
        violation = check_structure_mismatch("payload", producer, consumer)

        assert violation is not None
        assert (violation.producer, violation.consumer) == (
            {"structure": producer_shape},
            {"structure": consumer_shape},
        )

    @pytest.mark.parametrize(
        ("producer", "consumer"),
        [
            (_FIXED_SCHEMA, _OPEN_MAP),
            (_FIXED_SCHEMA, _TYPED_MAP),
            (_TYPED_MAP, _OPEN_MAP),
            (_FIXED_SCHEMA, _FIXED_SCHEMA),
            (_TYPED_MAP, _TYPED_MAP),
            (_OPEN_MAP, _OPEN_MAP),
            (_OPEN_MAP, create_field(FieldType.ARRAY, items=create_element())),
        ],
    )
    def test_returns_none_when_producer_is_as_constrained_as_consumer_or_not_both_objects(
        self, producer: ContractField, consumer: ContractField
    ) -> None:
        assert check_structure_mismatch("payload", producer, consumer) is None
