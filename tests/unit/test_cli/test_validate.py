from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from contract_sentinel.cli.validate import print_fix_suggestions, print_validation_report
from contract_sentinel.domain.report import ContractReport, PairViolations, ValidationReport
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity
from tests.helpers import create_violation

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.violation import Violation

_TYPE_MISMATCH = create_violation(
    RuleName.TYPE_MISMATCH,
    field_path="id",
    message="Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.",
    producer_fix="Change field 'id' to an integer.",
    consumer_fix="Change field 'id' to a string.",
)
_NULLABILITY_MISMATCH = create_violation(
    RuleName.NULLABILITY_MISMATCH,
    field_path="name",
    message="Field 'name' is nullable in Producer but Consumer does not allow null.",
    producer_fix="Remove the nullable constraint from field 'name'.",
    consumer_fix="Mark field 'name' as nullable.",
)
_COUNTERPART_WARNING = create_violation(
    RuleName.COUNTERPART_MISMATCH,
    severity=Severity.WARNING,
    field_path="",
    message="Topic 'orders' has 1 producer(s) but no matching consumer.",
)


def _pair(
    *violations: Violation,
    producer_id: str | None = "svc-a/OrderProducer",
    consumer_id: str | None = "svc-b/OrderConsumer",
) -> PairViolations:
    return PairViolations(
        producer_id=producer_id, consumer_id=consumer_id, violations=list(violations)
    )


def _report(pairs_by_topic: dict[str, list[PairViolations]]) -> ValidationReport:
    return ValidationReport(
        contracts=[ContractReport(topic, pairs) for topic, pairs in pairs_by_topic.items()]
    )


# "orders" passes; "payments" has one passing and one failing pair.
_MIXED_REPORT = _report(
    {
        "orders": [_pair()],
        "payments": [
            _pair(consumer_id="svc-c/PaymentConsumer"),
            _pair(_TYPE_MISMATCH, _NULLABILITY_MISMATCH),
        ],
    }
)


class TestPrintValidationReport:
    def test_prints_only_the_header_when_there_are_no_contracts(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        print_validation_report(ValidationReport(contracts=[]))

        assert capsys.readouterr().out == "\nContract Validation — PASSED\n\n\n"

    def test_hides_passed_contracts_and_pairs_by_default(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        print_validation_report(_MIXED_REPORT)

        assert capsys.readouterr().out == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  payments\n"
            "       svc-a/OrderProducer vs svc-b/OrderConsumer\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "         [CRITICAL] NULLABILITY_MISMATCH @ name\n"
            "         Field 'name' is nullable in Producer but Consumer does not allow null.\n"
            "\n"
        )

    def test_verbose_shows_passed_contracts_and_pairs(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        print_validation_report(_MIXED_REPORT, verbose=True)

        assert capsys.readouterr().out == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✓  orders\n"
            "       svc-a/OrderProducer vs svc-b/OrderConsumer\n"
            "  ✗  payments\n"
            "       svc-a/OrderProducer vs svc-c/PaymentConsumer\n"
            "       svc-a/OrderProducer vs svc-b/OrderConsumer\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "         [CRITICAL] NULLABILITY_MISMATCH @ name\n"
            "         Field 'name' is nullable in Producer but Consumer does not allow null.\n"
            "\n"
        )

    def test_shows_a_counterpart_warning_without_a_field_path_or_missing_side(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        report = _report({"orders": [_pair(_COUNTERPART_WARNING, consumer_id=None)]})

        print_validation_report(report, verbose=True)

        assert capsys.readouterr().out == (
            "\nContract Validation — PASSED\n"
            "\n"
            "  ✓  orders\n"
            "       svc-a/OrderProducer vs (none)\n"
            "         [WARNING] COUNTERPART_MISMATCH\n"
            "         Topic 'orders' has 1 producer(s) but no matching consumer.\n"
            "\n"
        )

    def test_markdown_wraps_the_report_in_a_fenced_block(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        report = _report({"orders": [_pair(_TYPE_MISMATCH)]})

        print_validation_report(report, markdown=True)

        assert capsys.readouterr().out == (
            "```\n"
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       svc-a/OrderProducer vs svc-b/OrderConsumer\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
            "```\n"
            "\n"
        )


class TestPrintFixSuggestions:
    def test_prints_nothing_when_no_pair_has_a_critical_violation(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        report = _report({"orders": [_pair(), _pair(_COUNTERPART_WARNING, consumer_id=None)]})

        print_fix_suggestions(report, local_name=None)

        assert capsys.readouterr().out == ""

    def test_numbers_the_fixes_of_failing_pairs_and_skips_warnings(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        report = _report(
            {
                "orders": [_pair()],
                "payments": [
                    _pair(consumer_id="svc-c/PaymentConsumer"),
                    _pair(_TYPE_MISMATCH, _COUNTERPART_WARNING, _NULLABILITY_MISMATCH),
                ],
            }
        )

        print_fix_suggestions(report, local_name=None)

        assert capsys.readouterr().out == (
            "\nFix Suggestions\n"
            "\n"
            "  payments\n"
            "\n"
            "       svc-a/OrderProducer vs svc-b/OrderConsumer\n"
            "\n"
            "         Fix on Producer side — copy & paste to your agent:\n"
            "\n"
            "           1. Change field 'id' to an integer.\n"
            "           2. Remove the nullable constraint from field 'name'.\n"
            "\n"
            "         Fix on Consumer side — copy & paste to your agent:\n"
            "\n"
            "           1. Change field 'id' to a string.\n"
            "           2. Mark field 'name' as nullable.\n"
            "\n"
            "\n"
        )

    @pytest.mark.parametrize(
        ("local_name", "consumer_id", "producer_side", "consumer_side"),
        [
            (None, "svc-b/OrderConsumer", "Producer side", "Consumer side"),
            ("svc-a", "svc-b/OrderConsumer", "your side (Producer)", "their side (Consumer)"),
            ("svc-b", "svc-b/OrderConsumer", "their side (Producer)", "your side (Consumer)"),
            ("svc-a", "svc-a/OrderConsumer", "your side (Producer)", "your side (Consumer)"),
        ],
    )
    def test_labels_each_side_relative_to_the_local_repository(
        self,
        capsys: pytest.CaptureFixture[str],
        local_name: str | None,
        consumer_id: str,
        producer_side: str,
        consumer_side: str,
    ) -> None:
        report = _report({"orders": [_pair(_TYPE_MISMATCH, consumer_id=consumer_id)]})

        print_fix_suggestions(report, local_name)

        assert _fix_labels(capsys.readouterr().out) == [
            f"Fix on {producer_side} — copy & paste to your agent:",
            f"Fix on {consumer_side} — copy & paste to your agent:",
        ]


def _fix_labels(output: str) -> list[str]:
    return [line.strip() for line in output.splitlines() if line.strip().startswith("Fix on")]
