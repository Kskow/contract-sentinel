from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.type_mismatch import check_type_mismatch
from contract_warden.domain.rules.violation import Severity, Violation
from contract_warden.domain.schema import ContractField, FieldType

_INTEGER = ContractField(FieldType.INTEGER)
_NUMBER = ContractField(FieldType.NUMBER)
_NUMBER_IN_A_STRING = ContractField(FieldType.STRING, numeric_type=FieldType.NUMBER)
_UNTYPED = ContractField(FieldType.ANY)


class TestCheckTypeMismatch:
    def test_fails_when_producer_sends_a_number_and_consumer_reads_an_integer(self) -> None:
        assert check_type_mismatch("id", _NUMBER, _INTEGER) == Violation(
            rule=RuleName.TYPE_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="id",
            message="Field 'id' is a 'number' in Producer but Consumer expects a 'integer'.",
            producer_fix="Change the type of field 'id' from 'number' to 'integer'.",
            consumer_fix="Change the type of field 'id' from 'integer' to 'number'.",
        )

    def test_fails_when_producer_sends_a_string_and_consumer_reads_a_number(self) -> None:
        text = ContractField(FieldType.STRING)

        assert check_type_mismatch("id", text, _NUMBER) is not None

    def test_fails_when_producer_sends_a_number_in_a_string_and_consumer_reads_an_integer(
        self,
    ) -> None:
        assert check_type_mismatch("id", _NUMBER_IN_A_STRING, _INTEGER) is not None

    def test_passes_when_producer_sends_a_number_in_a_string_and_consumer_reads_a_number(
        self,
    ) -> None:
        assert check_type_mismatch("id", _NUMBER_IN_A_STRING, _NUMBER) is None

    def test_passes_when_producer_sends_an_integer_and_consumer_reads_a_number(self) -> None:
        assert check_type_mismatch("id", _INTEGER, _NUMBER) is None

    def test_passes_when_types_are_the_same(self) -> None:
        assert check_type_mismatch("id", _INTEGER, _INTEGER) is None

    def test_passes_when_either_side_is_untyped(self) -> None:
        assert check_type_mismatch("id", _UNTYPED, _INTEGER) is None
        assert check_type_mismatch("id", _INTEGER, _UNTYPED) is None
