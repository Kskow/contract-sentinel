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
        print_validation_report(_FAILED_REPORT)

        assert capsys.readouterr().out == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  payments\n"
            "       svc-a/Order vs svc-b/Order\n"
            "         [CRITICAL] NULLABILITY_MISMATCH @ id\n"
            "         Null is rejected.\n"
            "         [WARNING] COUNTERPART_MISMATCH\n"
            "         No consumer.\n"
            "\n"
        )

    def test_verbose_lists_passed_contracts_too(self, capsys: pytest.CaptureFixture[str]) -> None:
        print_validation_report(_FAILED_REPORT, verbose=True)

        assert "  ✓  orders\n       svc-a/Order vs svc-c/Order\n" in capsys.readouterr().out

    def test_lists_a_passed_contract_with_a_warning(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        print_validation_report(ValidationReport([ContractReport("orders", [_WARNING_PAIR])]))

        assert capsys.readouterr().out == (
            "\nContract Validation — PASSED\n"
            "\n"
            "  ✓  orders\n"
            "       svc-a/Order vs (none)\n"
            "         [WARNING] COUNTERPART_MISMATCH\n"
            "         No consumer.\n"
            "\n"
        )

    @pytest.mark.parametrize(
        ("repository", "plan"), [("svc-a", CONSUMER_FIRST), ("svc-b", PRODUCER_FIRST)]
    )
    def test_adds_a_safe_plan_to_a_breaking_change_of_the_repository(
        self, capsys: pytest.CaptureFixture[str], repository: str, plan: str
    ) -> None:
        print_validation_report(_FAILED_REPORT, repository)

        assert capsys.readouterr().out.endswith(
            "         Null is rejected.\n"
            f"         Safe plan: {plan}\n"
            "         [WARNING] COUNTERPART_MISMATCH\n"
            "         No consumer.\n"
            "\n"
        )

    def test_markdown_puts_the_report_in_a_code_block(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        print_validation_report(ValidationReport([]), markdown=True)

        assert capsys.readouterr().out == "```\n\nContract Validation — PASSED\n\n\n```\n\n"
