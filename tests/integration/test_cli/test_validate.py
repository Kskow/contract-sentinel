from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from contract_sentinel.cli.main import app
from contract_sentinel.cli.validate import print_fix_suggestions_report, print_validation_report
from contract_sentinel.domain.fix_suggestions import PairFixSuggestion
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.report import (
    ContractReport,
    FixSuggestionsReport,
    PairViolations,
    TopicFixSuggestions,
    ValidationReport,
)
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractField, ContractSchema, UnknownFieldBehaviour

if TYPE_CHECKING:
    from pathlib import Path

    from contract_sentinel.adapters.contract_store import S3ContractStore


def _producer(field_type: str = "integer") -> ContractSchema:
    return ContractSchema(
        topic="orders",
        role=Role.PRODUCER,
        repository="orders-service",
        class_name="OrderProducerSchema",
        payload=ContractField(
            "object",
            fields={"id": ContractField(field_type, is_required=True)},
            unknown=UnknownFieldBehaviour.FORBID,
        ),
    )


def _consumer() -> ContractSchema:
    return ContractSchema(
        topic="orders",
        role=Role.CONSUMER,
        repository="test-repo",
        class_name="OrderConsumerSchema",
        payload=ContractField(
            "object",
            fields={"id": ContractField("integer", is_required=True)},
            unknown=UnknownFieldBehaviour.FORBID,
        ),
    )


def _seed(store: S3ContractStore, *schemas: ContractSchema) -> None:
    """Write one or more ContractSchemas to the store at their canonical keys."""
    for schema in schemas:
        store.put_file(schema.to_store_key(), json.dumps(schema.to_dict()))


def _seed_with_format_version(
    store: S3ContractStore, schema: ContractSchema, format_version: int
) -> None:
    """Write a contract as if it had been published in another format version."""
    content = {**schema.to_dict(), "format_version": format_version}
    store.put_file(schema.to_store_key(), json.dumps(content))


_FORMAT_VERSION_ERROR = (
    "Error: Contract orders/producer/orders-service/OrderProducerSchema uses format version 1,"
    " but this version of contract-sentinel reads version 2."
    " Republish it with `sentinel publish-contracts`.\n"
)


# Local consumer marshmallow schema written to a temp file for `sentinel validate-local` tests.
_LOCAL_CONSUMER_SRC = """\
import marshmallow as ma
from contract_sentinel import contract, Role

@contract(topic="orders", role=Role.CONSUMER)
class OrderConsumerSchema(ma.Schema):
    id = ma.fields.Integer(required=True)
"""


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


class TestValidateLocal:
    def test_passes_when_schemas_are_compatible(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer())
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        result = CliRunner().invoke(
            app, ["validate-local-contracts", "--path", str(tmp_path)], env=cli_env
        )

        assert result.exit_code == 0
        assert result.output == "\nContract Validation — PASSED\n\n\n"

    def test_verbose_flag_shows_passed_contracts(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer())
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        result = CliRunner().invoke(
            app, ["validate-local-contracts", "--path", str(tmp_path), "--verbose"], env=cli_env
        )

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Validation — PASSED\n"
            "\n"
            "  ✓  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "\n"
        )

    def test_fails_when_schemas_are_incompatible(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"))
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        result = CliRunner().invoke(
            app, ["validate-local-contracts", "--path", str(tmp_path)], env=cli_env
        )

        assert result.exit_code == 1
        assert result.output == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
        )

    def test_dry_run_still_prints_violations_but_exits_zero(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"))
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        result = CliRunner().invoke(
            app, ["validate-local-contracts", "--path", str(tmp_path), "--dry-run"], env=cli_env
        )

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
        )

    def test_markdown_flag_wraps_output_in_fenced_block(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer())
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        result = CliRunner().invoke(
            app, ["validate-local-contracts", "--path", str(tmp_path), "--markdown"], env=cli_env
        )

        assert result.exit_code == 0
        assert result.output == "```\n\nContract Validation — PASSED\n\n\n```\n\n"

    def test_markdown_flag_produces_plain_output_without_ansi_on_failure(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"))
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        # color=True forces click to preserve ANSI codes — verifies none slip through.
        result = CliRunner().invoke(
            app,
            ["validate-local-contracts", "--path", str(tmp_path), "--markdown"],
            env=cli_env,
            color=True,
        )

        assert result.exit_code == 1
        assert "\x1b" not in result.output
        assert result.output == (
            "```\n"
            "\nContract Validation — FAILED\n\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
            "```\n\n"
        )

    def test_markdown_and_how_to_fix_produce_two_fenced_blocks(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"))
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        result = CliRunner().invoke(
            app,
            ["validate-local-contracts", "--path", str(tmp_path), "--markdown", "--how-to-fix"],
            env=cli_env,
        )

        assert result.exit_code == 1
        assert result.output == (
            "```\n"
            "\nContract Validation — FAILED\n\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
            "```\n\n"
            "```\n"
            "\nFix Suggestions\n\n"
            "  orders\n"
            "\n       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n\n"
            "         Fix on their side (Producer) — copy & paste to your agent:\n\n"
            "           1. Change the type of field 'id' from 'string' to 'integer'.\n"
            "\n"
            "         Fix on your side (Consumer) — copy & paste to your agent:\n\n"
            "           1. Change the type of field 'id' from 'integer' to 'string'.\n"
            "\n"
            "\n"
            "```\n\n"
        )

    def test_how_to_fix_prints_fix_suggestions_after_validation_report(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"))
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        result = CliRunner().invoke(
            app,
            ["validate-local-contracts", "--path", str(tmp_path), "--how-to-fix"],
            env=cli_env,
        )

        assert result.exit_code == 1
        assert result.output == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
            "\nFix Suggestions\n"
            "\n"
            "  orders\n"
            "\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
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

    def test_exits_with_error_when_a_stored_contract_has_another_format_version(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed_with_format_version(s3_store, _producer(), format_version=1)
        (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)

        result = CliRunner().invoke(
            app, ["validate-local-contracts", "--path", str(tmp_path)], env=cli_env
        )

        assert result.exit_code == 1
        assert result.output == _FORMAT_VERSION_ERROR


class TestValidatePublished:
    def test_passes_when_schemas_are_compatible(
        self,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(), _consumer())

        result = CliRunner().invoke(app, ["validate-published-contracts"], env=cli_env)

        assert result.exit_code == 0
        assert result.output == "\nContract Validation — PASSED\n\n\n"

    def test_verbose_flag_shows_passed_contracts(
        self,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(), _consumer())

        result = CliRunner().invoke(app, ["validate-published-contracts", "--verbose"], env=cli_env)

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Validation — PASSED\n"
            "\n"
            "  ✓  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "\n"
        )

    def test_fails_when_schemas_are_incompatible(
        self,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"), _consumer())

        result = CliRunner().invoke(app, ["validate-published-contracts"], env=cli_env)

        assert result.exit_code == 1
        assert result.output == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
        )

    def test_dry_run_still_prints_violations_but_exits_zero(
        self,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"), _consumer())

        result = CliRunner().invoke(app, ["validate-published-contracts", "--dry-run"], env=cli_env)

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
        )

    def test_markdown_flag_wraps_output_in_fenced_block(
        self,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(), _consumer())

        result = CliRunner().invoke(
            app, ["validate-published-contracts", "--markdown"], env=cli_env
        )

        assert result.exit_code == 0
        assert result.output == "```\n\nContract Validation — PASSED\n\n\n```\n\n"

    def test_markdown_and_how_to_fix_produce_two_fenced_blocks(
        self,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"), _consumer())

        result = CliRunner().invoke(
            app, ["validate-published-contracts", "--markdown", "--how-to-fix"], env=cli_env
        )

        assert result.exit_code == 1
        assert result.output == (
            "```\n"
            "\nContract Validation — FAILED\n\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
            "```\n\n"
            "```\n"
            "\nFix Suggestions\n\n"
            "  orders\n"
            "\n       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n\n"
            "         Fix on Producer side — copy & paste to your agent:\n\n"
            "           1. Change the type of field 'id' from 'string' to 'integer'.\n"
            "\n"
            "         Fix on Consumer side — copy & paste to your agent:\n\n"
            "           1. Change the type of field 'id' from 'integer' to 'string'.\n"
            "\n"
            "\n"
            "```\n\n"
        )

    def test_how_to_fix_prints_fix_suggestions_with_generic_labels(
        self,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _producer(field_type="string"), _consumer())

        result = CliRunner().invoke(
            app, ["validate-published-contracts", "--how-to-fix"], env=cli_env
        )

        assert result.exit_code == 1
        assert result.output == (
            "\nContract Validation — FAILED\n"
            "\n"
            "  ✗  orders\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
            "         [CRITICAL] TYPE_MISMATCH @ id\n"
            "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
            "\n"
            "\nFix Suggestions\n"
            "\n"
            "  orders\n"
            "\n"
            "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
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

    def test_exits_with_error_when_a_stored_contract_has_another_format_version(
        self,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        _seed(s3_store, _consumer())
        _seed_with_format_version(s3_store, _producer(), format_version=1)

        result = CliRunner().invoke(app, ["validate-published-contracts"], env=cli_env)

        assert result.exit_code == 1
        assert result.output == _FORMAT_VERSION_ERROR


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
