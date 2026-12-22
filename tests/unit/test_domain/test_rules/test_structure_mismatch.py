from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.structure_mismatch import check_structure_mismatch
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractField, FieldType

_OPEN_MAP = ContractField(FieldType.OBJECT)
_TYPED_MAP = ContractField(FieldType.OBJECT, values=ContractField(FieldType.INTEGER))
_FIXED_SCHEMA = ContractField(FieldType.OBJECT, fields={"id": ContractField(FieldType.INTEGER)})


class TestCheckStructureMismatch:
    def test_fails_when_producer_sends_an_open_map_and_consumer_reads_a_typed_map(self) -> None:
        assert check_structure_mismatch("payload", _OPEN_MAP, _TYPED_MAP) == Violation(
            rule=RuleName.STRUCTURE_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="payload",
            message=(
                "Field 'payload' is an open map in Producer but Consumer expects a typed map."
            ),
            producer_fix="Change field 'payload' to a typed map.",
            consumer_fix="Change field 'payload' to an open map.",
        )

    def test_fails_when_producer_sends_a_typed_map_and_consumer_reads_a_fixed_schema(self) -> None:
        assert check_structure_mismatch("payload", _TYPED_MAP, _FIXED_SCHEMA) is not None

    def test_passes_when_producer_is_more_constrained(self) -> None:
        assert check_structure_mismatch("payload", _FIXED_SCHEMA, _TYPED_MAP) is None

    def test_passes_when_both_have_the_same_structure(self) -> None:
        assert check_structure_mismatch("payload", _OPEN_MAP, _OPEN_MAP) is None

    def test_ignores_fields_that_are_not_objects(self) -> None:
        tags = ContractField(FieldType.ARRAY)

        assert check_structure_mismatch("payload", tags, _FIXED_SCHEMA) is None
