import pytest

from contract_sentinel.cli.validate import print_fix_suggestions, print_validation_report
from contract_sentinel.domain.report import ContractReport, PairViolations, ValidationReport
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation

_TYPE_MISMATCH = Violation(
    RuleName.TYPE_MISMATCH,
    Severity.CRITICAL,
    field_path="id",
    message="Types differ.",
    producer_fix="Send an integer.",
    consumer_fix="Read a string.",
)
_NO_COUNTERPART = Violation(
    RuleName.COUNTERPART_MISMATCH, Severity.WARNING, field_path="", message="No consumer."
)

_PASSED_PAIR = PairViolations("svc-a/Order", "svc-c/Order", [])
_FAILED_PAIR = PairViolations("svc-a/Order", "svc-b/Order", [_TYPE_MISMATCH, _NO_COUNTERPART])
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
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Types differ.\n"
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

    def test_markdown_puts_the_report_in_a_code_block(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        print_validation_report(ValidationReport([]), markdown=True)

        assert capsys.readouterr().out == "```\n\nContract Validation — PASSED\n\n\n```\n\n"


class TestPrintFixSuggestions:
    def test_numbers_the_fixes_of_failed_pairs(self, capsys: pytest.CaptureFixture[str]) -> None:
        print_fix_suggestions(_FAILED_REPORT, local_name=None)

        assert capsys.readouterr().out == (
            "\nFix Suggestions\n"
            "\n"
            "  payments\n"
            "\n"
            "       svc-a/Order vs svc-b/Order\n"
            "\n"
            "         Fix on Producer side — copy & paste to your agent:\n"
            "\n"
            "           1. Send an integer.\n"
            "\n"
            "         Fix on Consumer side — copy & paste to your agent:\n"
            "\n"
            "           1. Read a string.\n"
            "\n"
            "\n"
        )

    def test_tells_the_local_side_from_the_other(self, capsys: pytest.CaptureFixture[str]) -> None:
        print_fix_suggestions(_FAILED_REPORT, local_name="svc-a")

        output = capsys.readouterr().out
        assert "Fix on your side (Producer)" in output
        assert "Fix on their side (Consumer)" in output

    def test_prints_nothing_when_validation_passed(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        report = ValidationReport([ContractReport("orders", [_WARNING_PAIR])])

        print_fix_suggestions(report, local_name=None)

        assert capsys.readouterr().out == ""
