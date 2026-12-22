import pytest

from contract_warden.cli.validate import print_validation_report
from contract_warden.domain.report import ContractReport, PairViolations, ValidationReport
from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.safe_plan import CONSUMER_FIRST, PRODUCER_FIRST
from contract_warden.domain.rules.violation import Severity, Violation

_NULL_REJECTED = Violation(
    RuleName.NULLABILITY_MISMATCH, Severity.CRITICAL, field_path="id", message="Null is rejected."
)
_NO_COUNTERPART = Violation(
    RuleName.COUNTERPART_MISMATCH, Severity.WARNING, field_path="", message="No consumer."
)

_PASSED_PAIR = PairViolations("svc-a/Order", "svc-c/Order", [])
_FAILED_PAIR = PairViolations("svc-a/Order", "svc-b/Order", [_NULL_REJECTED, _NO_COUNTERPART])
_WARNING_PAIR = PairViolations("svc-a/Order", None, [_NO_COUNTERPART])

_FAILED_REPORT = ValidationReport(
    [
        ContractReport("orders", [_PASSED_PAIR]),
        ContractReport("payments", [_PASSED_PAIR, _FAILED_PAIR]),
    ]
)


class TestPrintValidationReport:
    def test_lists_only_contracts_with_violations(self, capsys: pytest.CaptureFixture[str]) -> None:
        print_validation_report(_FAILED_REPORT, "svc-a")

        assert capsys.readouterr().out == (
            "\nContract Validation — FAILED\n"
            "1 breaking change, 1 warning\n"
            "\n"
            "✗  payments\n"
            "\n"
            "   svc-a/Order → svc-b/Order\n"
            "\n"
            "     ✗  Null is rejected.  [NULLABILITY_MISMATCH]\n"
            f"        Safe plan: {CONSUMER_FIRST}\n"
            "\n"
            "     !  No consumer.  [COUNTERPART_MISMATCH]\n"
            "\n"
        )

    def test_verbose_lists_passed_contracts_too(self, capsys: pytest.CaptureFixture[str]) -> None:
        print_validation_report(_FAILED_REPORT, "svc-a", verbose=True)

        assert "✓  orders\n\n   svc-a/Order → svc-c/Order\n" in capsys.readouterr().out

    def test_lists_a_passed_contract_with_a_warning(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        report = ValidationReport([ContractReport("orders", [_WARNING_PAIR])])

        print_validation_report(report, "svc-a")

        assert capsys.readouterr().out == (
            "\nContract Validation — PASSED\n"
            "0 breaking changes, 1 warning\n"
            "\n"
            "✓  orders\n"
            "\n"
            "   svc-a/Order\n"
            "\n"
            "     !  No consumer.  [COUNTERPART_MISMATCH]\n"
            "\n"
        )

    def test_the_safe_plan_is_for_the_given_repository(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        print_validation_report(_FAILED_REPORT, "svc-b")

        assert f"Safe plan: {PRODUCER_FIRST}\n" in capsys.readouterr().out

    def test_markdown_uses_headings_and_lists(self, capsys: pytest.CaptureFixture[str]) -> None:
        print_validation_report(_FAILED_REPORT, "svc-a", markdown=True)

        assert capsys.readouterr().out == (
            "\n### ❌ Contract validation failed\n"
            "1 breaking change, 1 warning\n"
            "\n"
            "#### ❌ payments\n"
            "\n"
            "**svc-a/Order → svc-b/Order**\n"
            "\n"
            "- ❌ Null is rejected. `NULLABILITY_MISMATCH`\n"
            f"  - **Safe plan:** {CONSUMER_FIRST}\n"
            "\n"
            "- ⚠️ No consumer. `COUNTERPART_MISMATCH`\n"
            "\n"
        )
