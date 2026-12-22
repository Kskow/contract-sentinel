from contract_warden.domain.rules.missing_field import check_missing_field
from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.violation import Severity, Violation
from contract_warden.domain.schema import ContractField, FieldType


class TestCheckMissingField:
    def test_fails_when_consumer_requires_the_field(self) -> None:
        consumer = ContractField(FieldType.STRING, is_required=True)

        assert check_missing_field("email", consumer) == Violation(
            rule=RuleName.MISSING_FIELD,
            severity=Severity.CRITICAL,
            field_path="email",
            message="Field 'email' is missing in Producer but required in Consumer.",
        )

    def test_passes_when_the_field_is_optional(self) -> None:
        assert check_missing_field("email", ContractField(FieldType.STRING)) is None
