import pytest

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.type_mismatch import check_type_mismatch
from contract_sentinel.domain.rules.violation import Severity, Violation
from tests.unit.helpers import create_field


class TestTypeMismatch:
    def test_returns_violation_when_consumer_cannot_read_producer_type(self) -> None:
        violation = check_type_mismatch("id", create_field("string"), create_field("integer"))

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
        assert check_type_mismatch("id", create_field("number"), create_field("integer"))

    @pytest.mark.parametrize(
        ("producer_type", "consumer_type"),
        [("string", "string"), ("object", "object"), ("integer", "number")],
    )
    def test_returns_none_when_consumer_can_read_producer_type(
        self, producer_type: str, consumer_type: str
    ) -> None:
        producer = create_field(producer_type)
        consumer = create_field(consumer_type)

        assert check_type_mismatch("id", producer, consumer) is None
