from contract_sentinel.domain.report import (
    ContractReport,
    PairViolations,
    ValidationReport,
    ValidationStatus,
)
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation

_CRITICAL = Violation(RuleName.TYPE_MISMATCH, Severity.CRITICAL, "id", "Types differ.")
_WARNING = Violation(RuleName.COUNTERPART_MISMATCH, Severity.WARNING, "", "No consumer.")


class TestStatus:
    def test_fails_on_a_critical_violation(self) -> None:
        pair = PairViolations("svc-a/Order", "svc-b/Order", [_WARNING, _CRITICAL])
        contract = ContractReport("orders", [pair])

        assert pair.critical_violations == [_CRITICAL]
        assert contract.status is ValidationStatus.FAILED
        assert ValidationReport([contract]).status is ValidationStatus.FAILED

    def test_passes_with_only_a_warning(self) -> None:
        pair = PairViolations("svc-a/Order", None, [_WARNING])
        contract = ContractReport("orders", [pair])

        assert contract.status is ValidationStatus.PASSED
        assert ValidationReport([contract]).status is ValidationStatus.PASSED
