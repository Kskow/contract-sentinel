from contract_warden.domain.rules.allowed_values_mismatch import check_allowed_values_mismatch
from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField, FieldType

_ANY_TEXT = ContractField(FieldType.STRING)
_ACTIVE = ContractField(FieldType.STRING, allowed_values=["active"])


class TestCheckAllowedValuesMismatch:
    def test_fails_when_producer_can_send_a_value_consumer_does_not_accept(self) -> None:
        producer = ContractField(FieldType.STRING, allowed_values=["active", "deleted"])
        message = (
            "Field 'status' Producer can emit ['deleted']"
            " but Consumer does not accept those values."
        )

        assert check_allowed_values_mismatch("status", producer, _ACTIVE) == Violation(
            RuleName.ALLOWED_VALUES_MISMATCH, Severity.CRITICAL, "status", message
        )

    def test_fails_when_only_consumer_restricts_values(self) -> None:
        message = (
            "Field 'status' Producer has no allowed-values constraint but Consumer restricts"
            " accepted values — Producer may emit values Consumer will reject."
        )

        assert check_allowed_values_mismatch("status", _ANY_TEXT, _ACTIVE) == Violation(
            RuleName.ALLOWED_VALUES_MISMATCH, Severity.CRITICAL, "status", message
        )

    def test_passes_when_only_producer_restricts_values(self) -> None:
        assert check_allowed_values_mismatch("status", _ACTIVE, _ANY_TEXT) is None

    def test_passes_when_consumer_accepts_every_value(self) -> None:
        producer = ContractField(FieldType.OBJECT, allowed_values=[{"mode": "a"}])
        consumer = ContractField(FieldType.OBJECT, allowed_values=[{"mode": "a"}, {"mode": "b"}])

        assert check_allowed_values_mismatch("status", producer, consumer) is None
