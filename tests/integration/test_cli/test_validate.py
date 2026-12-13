from __future__ import annotations

import json
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from contract_sentinel.cli.main import app
from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.schema import FieldType
from tests.helpers import create_field, create_schema

if TYPE_CHECKING:
    from pathlib import Path

    from click.testing import Result

    from contract_sentinel.adapters.contract_store import S3ContractStore
    from contract_sentinel.domain.schema import ContractSchema


def _producer(field_type: FieldType = FieldType.INTEGER) -> ContractSchema:
    return create_schema(
        {"id": create_field(field_type)},
        topic="orders",
        role=Role.PRODUCER,
        repository="orders-service",
        class_name="OrderProducerSchema",
    )


def _consumer() -> ContractSchema:
    return create_schema(
        {"id": create_field(FieldType.INTEGER)},
        topic="orders",
        role=Role.CONSUMER,
        repository="test-repo",
        class_name="OrderConsumerSchema",
    )


def _seed(store: S3ContractStore, *schemas: ContractSchema) -> None:
    for schema in schemas:
        store.put_file(schema.to_store_key(), json.dumps(schema.to_dict()))


def _seed_with_format_version(
    store: S3ContractStore, schema: ContractSchema, format_version: int
) -> None:
    content = {**schema.to_dict(), "format_version": format_version}
    store.put_file(schema.to_store_key(), json.dumps(content))


def _run_local(tmp_path: Path, cli_env: dict[str, str], *flags: str, color: bool = False) -> Result:
    (tmp_path / "consumer.py").write_text(_LOCAL_CONSUMER_SRC)
    args = ["validate-local-contracts", "--path", str(tmp_path), *flags]
    return CliRunner().invoke(app, args, env=cli_env, color=color)


def _run_published(cli_env: dict[str, str], *flags: str) -> Result:
    return CliRunner().invoke(app, ["validate-published-contracts", *flags], env=cli_env)


_LOCAL_CONSUMER_SRC = """\
import marshmallow as ma
from contract_sentinel import contract, Role

@contract(topic="orders", role=Role.CONSUMER)
class OrderConsumerSchema(ma.Schema):
    id = ma.fields.Integer(required=True)
"""

_PASSED_VERBOSE_OUTPUT = (
    "\nContract Validation — PASSED\n"
    "\n"
    "  ✓  orders\n"
    "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
    "\n"
)

_FAILED_OUTPUT = (
    "\nContract Validation — FAILED\n"
    "\n"
    "  ✗  orders\n"
    "       orders-service/OrderProducerSchema vs test-repo/OrderConsumerSchema\n"
    "         [CRITICAL] TYPE_MISMATCH @ id\n"
    "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
    "\n"
)

_FORMAT_VERSION_WARNING = (
    "       orders-service/OrderProducerSchema vs (none)\n"
    "         [WARNING] UNSUPPORTED_FORMAT\n"
    "         Contract orders/producer/orders-service/OrderProducerSchema uses format version 2,"
    " but this version of contract-sentinel reads only version 1."
    " Republish it with `sentinel publish-contracts`.\n"
)


class TestValidateLocal:
    def test_verbose_shows_the_passed_contract(
        self, tmp_path: Path, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer())

        result = _run_local(tmp_path, cli_env, "--verbose")

        assert result.exit_code == 0
        assert result.output == _PASSED_VERBOSE_OUTPUT

    def test_fails_when_schemas_are_incompatible(
        self, tmp_path: Path, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(field_type=FieldType.STRING))

        result = _run_local(tmp_path, cli_env)

        assert result.exit_code == 1
        assert result.output == _FAILED_OUTPUT

    def test_colours_a_failure_red(
        self, tmp_path: Path, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(field_type=FieldType.STRING))

        result = _run_local(tmp_path, cli_env, color=True)

        assert "\x1b[31m" in result.output

    def test_dry_run_still_prints_violations_but_exits_zero(
        self, tmp_path: Path, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(field_type=FieldType.STRING))

        result = _run_local(tmp_path, cli_env, "--dry-run")

        assert result.exit_code == 0
        assert result.output == _FAILED_OUTPUT

    def test_how_to_fix_labels_the_local_side(
        self, tmp_path: Path, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(field_type=FieldType.STRING))

        result = _run_local(tmp_path, cli_env, "--how-to-fix")

        assert result.output == _FAILED_OUTPUT + (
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

    def test_markdown_fences_both_sections_without_colours(
        self, tmp_path: Path, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(field_type=FieldType.STRING))

        result = _run_local(tmp_path, cli_env, "--markdown", "--how-to-fix", color=True)

        assert result.output.startswith(f"```\n{_FAILED_OUTPUT}```\n\n```\n\nFix Suggestions\n")
        assert result.output.endswith("\n```\n\n")
        assert "\x1b" not in result.output

    def test_fails_when_no_contract_classes_are_found(
        self, tmp_path: Path, cli_env: dict[str, str]
    ) -> None:
        args = ["validate-local-contracts", "--path", str(tmp_path)]

        result = CliRunner().invoke(app, args, env=cli_env)

        assert result.exit_code == 1
        assert result.output == (
            "Error: No @contract classes found under --path. Check --path, or pass --allow-empty.\n"
        )

    def test_allow_empty_passes_when_no_contract_classes_are_found(
        self, tmp_path: Path, cli_env: dict[str, str]
    ) -> None:
        args = ["validate-local-contracts", "--path", str(tmp_path), "--allow-empty"]

        result = CliRunner().invoke(app, args, env=cli_env)

        assert result.exit_code == 0
        assert result.output == (
            f"No @contract classes found under {tmp_path.resolve()}.\n"
            "\nContract Validation — PASSED\n\n\n"
        )

    def test_warns_and_passes_when_a_stored_contract_has_an_unreadable_format_version(
        self, tmp_path: Path, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed_with_format_version(s3_store, _producer(), format_version=2)

        result = _run_local(tmp_path, cli_env)

        assert result.exit_code == 0
        assert _FORMAT_VERSION_WARNING in result.output


class TestValidatePublished:
    def test_verbose_shows_the_passed_contract(
        self, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(), _consumer())

        result = _run_published(cli_env, "--verbose")

        assert result.exit_code == 0
        assert result.output == _PASSED_VERBOSE_OUTPUT

    def test_fails_when_schemas_are_incompatible(
        self, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(field_type=FieldType.STRING), _consumer())

        result = _run_published(cli_env)

        assert result.exit_code == 1
        assert result.output == _FAILED_OUTPUT

    def test_dry_run_still_prints_violations_but_exits_zero(
        self, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(field_type=FieldType.STRING), _consumer())

        result = _run_published(cli_env, "--dry-run")

        assert result.exit_code == 0
        assert result.output == _FAILED_OUTPUT

    def test_how_to_fix_uses_generic_labels(
        self, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _producer(field_type=FieldType.STRING), _consumer())

        result = _run_published(cli_env, "--how-to-fix")

        assert "Fix on Producer side — copy & paste to your agent:" in result.output
        assert "Fix on Consumer side — copy & paste to your agent:" in result.output

    def test_says_when_the_store_is_empty(self, cli_env: dict[str, str]) -> None:
        result = _run_published(cli_env)

        assert result.exit_code == 0
        assert result.output == (
            "No published contracts found in the store.\n\nContract Validation — PASSED\n\n\n"
        )

    def test_runs_without_a_configured_repository(self, cli_env: dict[str, str]) -> None:
        result = _run_published({**cli_env, "SENTINEL_REPOSITORY": ""})

        assert result.exit_code == 0

    def test_exits_with_error_when_the_bucket_does_not_exist(self, cli_env: dict[str, str]) -> None:
        result = _run_published({**cli_env, "SENTINEL_S3_BUCKET": "no-such-bucket-for-sentinel"})

        assert result.exit_code == 1
        assert result.output.startswith(
            "Error: S3 list of s3://no-such-bucket-for-sentinel/contract_tests/ failed: "
        )

    def test_warns_and_passes_when_a_stored_contract_has_an_unreadable_format_version(
        self, s3_store: S3ContractStore, cli_env: dict[str, str]
    ) -> None:
        _seed(s3_store, _consumer())
        _seed_with_format_version(s3_store, _producer(), format_version=2)

        result = _run_published(cli_env)

        assert result.exit_code == 0
        assert _FORMAT_VERSION_WARNING in result.output
