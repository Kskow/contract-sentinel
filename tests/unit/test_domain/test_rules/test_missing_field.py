from contract_warden.domain.rules.missing_field import check_missing_field
from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField, FieldType


class TestCheckMissingField:
    def test_fails_when_consumer_requires_the_field(self) -> None:
        consumer = ContractField(FieldType.STRING, is_required=True)
        message = "Field 'email' is missing in Producer but required in Consumer."

        assert check_missing_field("email", consumer) == Violation(
            RuleName.MISSING_FIELD, Severity.CRITICAL, "email", message
        )

    def test_passes_when_the_field_is_optional(self) -> None:
        assert check_missing_field("email", ContractField(FieldType.STRING)) is None
