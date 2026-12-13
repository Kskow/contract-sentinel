import pytest

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.type_mismatch import check_type_mismatch
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import FieldType
from tests.helpers import create_field


class TestTypeMismatch:
    def test_returns_violation_when_consumer_cannot_read_producer_type(self) -> None:
        violation = check_type_mismatch(
            "id", create_field(FieldType.STRING), create_field(FieldType.INTEGER)
        )

        assert violation == Violation(
            rule=RuleName.TYPE_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="id",
            producer={"type": "string"},
            consumer={"type": "integer"},
            message="Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.",
            producer_fix="Change the type of field 'id' from 'string' to 'integer'.",
            consumer_fix="Change the type of field 'id' from 'integer' to 'string'.",
        )

    def test_returns_violation_when_producer_sends_number_and_consumer_expects_integer(
        self,
    ) -> None:
        assert check_type_mismatch(
            "id", create_field(FieldType.NUMBER), create_field(FieldType.INTEGER)
        )

    @pytest.mark.parametrize(
        ("producer_type", "consumer_type"),
        [
            (FieldType.STRING, FieldType.STRING),
            (FieldType.OBJECT, FieldType.OBJECT),
            (FieldType.INTEGER, FieldType.NUMBER),
        ],
    )
    def test_returns_none_when_consumer_can_read_producer_type(
        self, producer_type: FieldType, consumer_type: FieldType
    ) -> None:
        producer = create_field(producer_type)
        consumer = create_field(consumer_type)

        assert check_type_mismatch("id", producer, consumer) is None

    @pytest.mark.parametrize(
        ("producer_type", "consumer_type"),
        [(FieldType.ANY, FieldType.STRING), (FieldType.OBJECT, FieldType.ANY)],
    )
    def test_returns_none_when_either_side_is_untyped(
        self, producer_type: FieldType, consumer_type: FieldType
    ) -> None:
        producer = create_field(producer_type)
        consumer = create_field(consumer_type)

        assert check_type_mismatch("id", producer, consumer) is None
