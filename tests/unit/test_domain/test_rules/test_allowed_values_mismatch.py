from contract_sentinel.domain.rules.allowed_values_mismatch import check_allowed_values_mismatch
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractField, FieldType


class TestCheckAllowedValuesMismatch:
    def test_fails_when_producer_can_send_a_value_consumer_does_not_accept(self) -> None:
        producer = ContractField(FieldType.STRING, allowed_values=["active", "deleted"])
        consumer = ContractField(FieldType.STRING, allowed_values=["active"])

        assert check_allowed_values_mismatch("status", producer, consumer) == Violation(
            rule=RuleName.ALLOWED_VALUES_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="status",
            message=(
                "Field 'status' Producer can emit ['deleted']"
                " but Consumer does not accept those values."
            ),
            producer_fix="Restrict the allowed values for field 'status' to ['active'].",
            consumer_fix=(
                "Expand the allowed values for field 'status' to include ['active', 'deleted']."
            ),
        )

    def test_fails_when_only_consumer_restricts_values(self) -> None:
        producer = ContractField(FieldType.STRING)
        consumer = ContractField(FieldType.STRING, allowed_values=["active"])

        assert check_allowed_values_mismatch("status", producer, consumer) == Violation(
            rule=RuleName.ALLOWED_VALUES_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="status",
            message=(
                "Field 'status' Producer has no allowed-values constraint"
                " but Consumer restricts accepted values"
                " — Producer may emit values Consumer will reject."
            ),
            producer_fix=(
                "Add an allowed-values constraint to field 'status'"
                " whose values are a subset of ['active']."
            ),
            consumer_fix="Remove the allowed-values constraint from field 'status'.",
        )

    def test_passes_when_only_producer_restricts_values(self) -> None:
        producer = ContractField(FieldType.STRING, allowed_values=["active"])
        consumer = ContractField(FieldType.STRING)

        assert check_allowed_values_mismatch("status", producer, consumer) is None

    def test_passes_when_consumer_accepts_every_value(self) -> None:
        producer = ContractField(FieldType.OBJECT, allowed_values=[{"mode": "a"}])
        consumer = ContractField(FieldType.OBJECT, allowed_values=[{"mode": "a"}, {"mode": "b"}])

        assert check_allowed_values_mismatch("status", producer, consumer) is None
