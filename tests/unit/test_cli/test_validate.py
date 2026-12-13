from __future__ import annotations

import io
from contextlib import redirect_stdout

from contract_sentinel.cli.validate import print_fix_suggestions_report, print_validation_report
from contract_sentinel.domain.fix_suggestions import PairFixSuggestion
from contract_sentinel.domain.report import (
    ContractReport,
    FixSuggestionsReport,
    PairViolations,
    TopicFixSuggestions,
    ValidationReport,
)
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation


class TestPrintReport:
    def test_shows_passed_contract_when_verbose(self) -> None:
        report = ValidationReport(
            contracts=[
                ContractReport(
                    topic="orders",
                    pairs=[
                        PairViolations(
                            producer_id="orders-service/OrderProducerSchema",
                            consumer_id="test-repo/OrderConsumerSchema",
                            violations=[],
                        )
                    ],
                )
            ],
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_validation_report(report, verbose=True)

        assert buf.getvalue() == (
            "\nContract Validation — PASSED\n"
            "\n"
            "  ✓  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "\n"
        )

    def test_hides_passed_contracts_by_default(self) -> None:
        report = ValidationReport(
            contracts=[
                ContractReport(
                    topic="orders",
                    pairs=[],
                )
            ],
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_validation_report(report)

        assert buf.getvalue() == ("\nContract Validation — PASSED\n\n\n")

    def test_shows_failed_contract_with_violation(self) -> None:
        report = ValidationReport(
            contracts=[
                ContractReport(
                    topic="orders",
                    pairs=[
                        PairViolations(
                            producer_id="orders-service/OrderProducerSchema",
                            consumer_id="test-repo/OrderConsumerSchema",
                            violations=[
                                Violation(
                                    rule=RuleName.TYPE_MISMATCH,
                                    severity=Severity.CRITICAL,
                                    field_path="id",
                                    producer={"type": "string"},
                                    consumer={"type": "integer"},
                                    message=(
                                        "Field 'id' is a 'string' in Producer"
                                        " but Consumer expects a 'integer'."
                                    ),
                                )
                            ],
                        )
                    ],
                )
            ],
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_validation_report(report)

        assert buf.getvalue() == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
        )

    def test_shows_all_violations_for_failed_contract(self) -> None:
        report = ValidationReport(
            contracts=[
                ContractReport(
                    topic="orders",
                    pairs=[
                        PairViolations(
                            producer_id="orders-service/OrderProducerSchema",
                            consumer_id="test-repo/OrderConsumerSchema",
                            violations=[
                                Violation(
                                    rule=RuleName.TYPE_MISMATCH,
                                    severity=Severity.CRITICAL,
                                    field_path="id",
                                    producer={"type": "string"},
                                    consumer={"type": "integer"},
                                    message=(
                                        "Field 'id' is a 'string' in Producer"
                                        " but Consumer expects a 'integer'."
                                    ),
                                ),
                                Violation(
                                    rule=RuleName.NULLABILITY_MISMATCH,
                                    severity=Severity.CRITICAL,
                                    field_path="name",
                                    producer={"is_nullable": True},
                                    consumer={"is_nullable": False},
                                    message=(
                                        "Field 'name' is nullable in Producer"
                                        " but Consumer does not allow null."
                                    ),
                                ),
                            ],
                        )
                    ],
                )
            ],
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_validation_report(report)

        assert buf.getvalue() == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "         [CRITICAL] NULLABILITY_MISMATCH @ name\n"
            "         Field 'name' is nullable in Producer but Consumer does not allow null.\n"
            "\n"
        )

    def test_shows_all_topics_when_verbose(self) -> None:
        report = ValidationReport(
            contracts=[
                ContractReport(
                    topic="orders",
                    pairs=[
                        PairViolations(
                            producer_id="orders-service/OrderProducerSchema",
                            consumer_id="test-repo/OrderConsumerSchema",
                            violations=[],
                        )
                    ],
                ),
                ContractReport(
                    topic="payments",
                    pairs=[
                        PairViolations(
                            producer_id="payments-service/PaymentProducerSchema",
                            consumer_id="test-repo/PaymentConsumerSchema",
                            violations=[
                                Violation(
                                    rule=RuleName.TYPE_MISMATCH,
                                    severity=Severity.CRITICAL,
                                    field_path="id",
                                    producer={"type": "string"},
                                    consumer={"type": "integer"},
                                    message=(
                                        "Field 'id' is a 'string' in Producer"
                                        " but Consumer expects a 'integer'."
                                    ),
                                )
                            ],
                        )
                    ],
                ),
            ],
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_validation_report(report, verbose=True)

        assert buf.getvalue() == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✓  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "  ✗  payments\n"
            "       payments-service/PaymentProducerSchema vs test-repo/PaymentConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
        )

    def test_prints_only_header_when_no_contracts(self) -> None:
        report = ValidationReport(contracts=[])

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_validation_report(report)

        assert buf.getvalue() == ("\nContract Validation — PASSED\n\n\n")

    def test_markdown_wraps_passed_report_in_fenced_block(self) -> None:
        report = ValidationReport(contracts=[])

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_validation_report(report, markdown=True)

        assert buf.getvalue() == "```\n\nContract Validation — PASSED\n\n\n```\n\n"

    def test_markdown_wraps_failed_report_in_fenced_block(self) -> None:
        report = ValidationReport(
            contracts=[
                ContractReport(
                    topic="orders",
                    pairs=[
                        PairViolations(
                            producer_id="orders-service/OrderProducerSchema",
                            consumer_id="test-repo/OrderConsumerSchema",
                            violations=[
                                Violation(
                                    rule=RuleName.TYPE_MISMATCH,
                                    severity=Severity.CRITICAL,
                                    field_path="id",
                                    producer={"type": "string"},
                                    consumer={"type": "integer"},
                                    message=(
                                        "Field 'id' is a 'string' in Producer"
                                        " but Consumer expects a 'integer'."
                                    ),
                                )
                            ],
                        )
                    ],
                )
            ],
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_validation_report(report, markdown=True)

        assert buf.getvalue() == (
            "```\n"
            "\nContract Validation — FAILED\n\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
            "```\n\n"
        )


class TestPrintFixSuggestionsReport:
    def test_no_op_when_no_suggestions(self) -> None:
        report = FixSuggestionsReport(suggestions=[])

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_fix_suggestions_report(report, local_name=None)

        assert buf.getvalue() == ""

    def test_labels_producer_as_local_when_producer_id_matches_local_name(self) -> None:
        pair = PairFixSuggestion(
            producer_id="my-service/OrderProducerSchema",
            consumer_id="other-service/OrderConsumerSchema",
            producer_suggestions="1. Change the type of field 'id' from 'string' to 'integer'.",
            consumer_suggestions="1. Change the type of field 'id' from 'integer' to 'string'.",
        )
        report = FixSuggestionsReport(
            suggestions=[TopicFixSuggestions(topic="orders", pairs=[pair])]
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_fix_suggestions_report(report, local_name="my-service")

        assert buf.getvalue() == (
            "\nFix Suggestions\n"
            "\n"
            "  orders\n"
            "\n"
            "       my-service/OrderProducerSchema vs other-service/OrderConsumerSchema\n"
            "\n"
            "         Fix on your side (Producer) — copy & paste to your agent:\n"
            "\n"
            "           1. Change the type of field 'id' from 'string' to 'integer'.\n"
            "\n"
            "         Fix on their side (Consumer) — copy & paste to your agent:\n"
            "\n"
            "           1. Change the type of field 'id' from 'integer' to 'string'.\n"
            "\n"
            "\n"
        )

    def test_labels_consumer_as_local_when_consumer_id_matches_local_name(self) -> None:
        pair = PairFixSuggestion(
            producer_id="other-service/OrderProducerSchema",
            consumer_id="my-service/OrderConsumerSchema",
            producer_suggestions="1. Change the type of field 'id' from 'string' to 'integer'.",
            consumer_suggestions="1. Change the type of field 'id' from 'integer' to 'string'.",
        )
        report = FixSuggestionsReport(
            suggestions=[TopicFixSuggestions(topic="orders", pairs=[pair])]
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_fix_suggestions_report(report, local_name="my-service")

        assert buf.getvalue() == (
            "\nFix Suggestions\n"
            "\n"
            "  orders\n"
            "\n"
            "       other-service/OrderProducerSchema vs my-service/OrderConsumerSchema\n"
            "\n"
            "         Fix on their side (Producer) — copy & paste to your agent:\n"
            "\n"
            "           1. Change the type of field 'id' from 'string' to 'integer'.\n"
            "\n"
            "         Fix on your side (Consumer) — copy & paste to your agent:\n"
            "\n"
            "           1. Change the type of field 'id' from 'integer' to 'string'.\n"
            "\n"
            "\n"
        )

    def test_uses_generic_labels_when_local_name_is_none(self) -> None:
        pair = PairFixSuggestion(
            producer_id="svc-a/OrderProducerSchema",
            consumer_id="svc-b/OrderConsumerSchema",
            producer_suggestions="1. Change the type of field 'id' from 'string' to 'integer'.",
            consumer_suggestions="1. Change the type of field 'id' from 'integer' to 'string'.",
        )
        report = FixSuggestionsReport(
            suggestions=[TopicFixSuggestions(topic="orders", pairs=[pair])]
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_fix_suggestions_report(report, local_name=None)

        assert buf.getvalue() == (
            "\nFix Suggestions\n"
            "\n"
            "  orders\n"
            "\n"
            "       svc-a/OrderProducerSchema vs svc-b/OrderConsumerSchema\n"
            "\n"
            "         Fix on Producer side — copy & paste to your agent:\n"
            "\n"
            "           1. Change the type of field 'id' from 'string' to 'integer'.\n"
            "\n"
            "         Fix on Consumer side — copy & paste to your agent:\n"
            "\n"
            "           1. Change the type of field 'id' from 'integer' to 'string'.\n"
            "\n"
            "\n"
        )

    def test_markdown_no_op_when_no_suggestions(self) -> None:
        report = FixSuggestionsReport(suggestions=[])

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_fix_suggestions_report(report, local_name=None, markdown=True)

        assert buf.getvalue() == ""

    def test_markdown_wraps_suggestions_in_fenced_block(self) -> None:
        pair = PairFixSuggestion(
            producer_id="svc-a/OrderProducerSchema",
            consumer_id="svc-b/OrderConsumerSchema",
            producer_suggestions="1. Change the type of field 'id' from 'string' to 'integer'.",
            consumer_suggestions="1. Change the type of field 'id' from 'integer' to 'string'.",
        )
        report = FixSuggestionsReport(
            suggestions=[TopicFixSuggestions(topic="orders", pairs=[pair])]
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_fix_suggestions_report(report, local_name=None, markdown=True)

        assert buf.getvalue() == (
            "```\n"
            "\nFix Suggestions\n\n"
            "  orders\n"
            "\n       svc-a/OrderProducerSchema vs svc-b/OrderConsumerSchema\n\n"
            "         Fix on Producer side — copy & paste to your agent:\n\n"
            "           1. Change the type of field 'id' from 'string' to 'integer'.\n"
            "\n"
            "         Fix on Consumer side — copy & paste to your agent:\n\n"
            "           1. Change the type of field 'id' from 'integer' to 'string'.\n"
            "\n"
            "\n"
            "```\n\n"
        )

    def test_numbers_multiple_violations_in_block(self) -> None:
        pair = PairFixSuggestion(
            producer_id="svc-a/OrderProducerSchema",
            consumer_id="svc-b/OrderConsumerSchema",
            producer_suggestions=(
                "1. Change the type of field 'id' from 'string' to 'integer'.\n"
                "2. Remove the nullable constraint from field 'name'."
            ),
            consumer_suggestions=(
                "1. Change the type of field 'id' from 'integer' to 'string'.\n"
                "2. Mark field 'name' as nullable."
            ),
        )
        report = FixSuggestionsReport(
            suggestions=[TopicFixSuggestions(topic="orders", pairs=[pair])]
        )

        buf = io.StringIO()
        with redirect_stdout(buf):
            print_fix_suggestions_report(report, local_name=None)

        assert buf.getvalue() == (
            "\nFix Suggestions\n"
            "\n"
            "  orders\n"
            "\n"
            "       svc-a/OrderProducerSchema vs svc-b/OrderConsumerSchema\n"
            "\n"
            "         Fix on Producer side — copy & paste to your agent:\n"
            "\n"
            "           1. Change the type of field 'id' from 'string' to 'integer'.\n"
            "           2. Remove the nullable constraint from field 'name'.\n"
            "\n"
            "         Fix on Consumer side — copy & paste to your agent:\n"
            "\n"
            "           1. Change the type of field 'id' from 'integer' to 'string'.\n"
            "           2. Mark field 'name' as nullable.\n"
            "\n"
            "\n"
        )
