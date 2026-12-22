from contract_warden.domain.rules.type_mismatch import check_type_mismatch
from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField, FieldType

_INTEGER = ContractField(FieldType.INTEGER)
_NUMBER = ContractField(FieldType.NUMBER)
_NUMBER_IN_A_STRING = ContractField(FieldType.STRING, numeric_type=FieldType.NUMBER)
_UNTYPED = ContractField(FieldType.ANY)


class TestCheckTypeMismatch:
    def test_fails_when_producer_sends_a_number_and_consumer_reads_an_integer(self) -> None:
        message = "Field 'id' is a 'number' in Producer but Consumer expects a 'integer'."

        assert check_type_mismatch("id", _NUMBER, _INTEGER) == Violation(
            RuleName.TYPE_MISMATCH, Severity.CRITICAL, "id", message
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
