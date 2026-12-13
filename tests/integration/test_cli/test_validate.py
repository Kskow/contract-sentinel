from __future__ import annotations

import json
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from contract_sentinel.cli.main import app
from contract_sentinel.domain.participant import Role
from tests.helpers import create_field, create_schema

if TYPE_CHECKING:
    from pathlib import Path

    from contract_sentinel.adapters.contract_store import S3ContractStore
    from contract_sentinel.domain.schema import ContractSchema


def _producer(field_type: str = "integer") -> ContractSchema:
    return create_schema(
        {"id": create_field(field_type)},
        topic="orders",
        role=Role.PRODUCER,
        repository="orders-service",
        class_name="OrderProducerSchema",
    )


def _consumer() -> ContractSchema:
    return create_schema(
        {"id": create_field("integer")},
        topic="orders",
        role=Role.CONSUMER,
        repository="test-repo",
        class_name="OrderConsumerSchema",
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
