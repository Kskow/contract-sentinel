import json
from pathlib import Path

from typer.testing import CliRunner

from contract_warden.adapters.contract_store import S3ContractStore
from contract_warden.cli.main import app
from contract_warden.domain.participant import Role
from contract_warden.domain.schema import ContractField, ContractSchema, FieldType
from tests.helpers import create_schema

_LOCAL_CONSUMER = """
from marshmallow import Schema, fields
from contract_warden import Role, contract

@contract(topic="orders", role=Role.CONSUMER)
class OrderSchema(Schema):
    id = fields.Integer()
"""

_CONSUMER = create_schema({"id": ContractField(FieldType.INTEGER)}, role=Role.CONSUMER)
_COMPATIBLE_PRODUCER = create_schema(
    {"id": ContractField(FieldType.INTEGER)}, repository="orders-service"
)
_INCOMPATIBLE_PRODUCER = create_schema(
    {"id": ContractField(FieldType.STRING)}, repository="orders-service"
)

_PASSED_OUTPUT = (
    "\nContract Validation — PASSED\n"
    "\n"
    "  ✓  orders\n"
    "       orders-service/OrderSchema vs test-repo/OrderSchema\n"
    "\n"
)
_FAILED_OUTPUT = (
    "\nContract Validation — FAILED\n"
    "\n"
    "  ✗  orders\n"
    "       orders-service/OrderSchema vs test-repo/OrderSchema\n"
    "         [CRITICAL] TYPE_MISMATCH @ id\n"
    "         Field 'id' is a 'string' in Producer but Consumer expects a 'integer'.\n"
    "\n"
)


def _put(store: S3ContractStore, schema: ContractSchema) -> None:
    store.put_file(schema.to_store_key(), json.dumps(schema.to_dict()))


class TestValidateLocalContracts:
    def test_passes_when_schemas_are_compatible(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        (configured_project / "consumer.py").write_text(_LOCAL_CONSUMER)
        _put(s3_store, _COMPATIBLE_PRODUCER)

        result = CliRunner().invoke(app, ["validate-local-contracts", "--verbose"])

        assert result.exit_code == 0
        assert result.output == _PASSED_OUTPUT

    def test_fails_when_schemas_are_incompatible(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        (configured_project / "consumer.py").write_text(_LOCAL_CONSUMER)
        _put(s3_store, _INCOMPATIBLE_PRODUCER)

        result = CliRunner().invoke(app, ["validate-local-contracts"])

        assert result.exit_code == 1
        assert result.output == _FAILED_OUTPUT

    def test_dry_run_prints_violations_but_exits_zero(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        (configured_project / "consumer.py").write_text(_LOCAL_CONSUMER)
        _put(s3_store, _INCOMPATIBLE_PRODUCER)

        result = CliRunner().invoke(app, ["validate-local-contracts", "--dry-run"])

        assert result.exit_code == 0
        assert result.output == _FAILED_OUTPUT

    def test_a_failure_is_red_except_in_markdown(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        (configured_project / "consumer.py").write_text(_LOCAL_CONSUMER)
        _put(s3_store, _INCOMPATIBLE_PRODUCER)
        command = ["validate-local-contracts", "--how-to-fix"]

        terminal = CliRunner().invoke(app, command, color=True)
        markdown = CliRunner().invoke(app, [*command, "--markdown"], color=True)

        assert "\x1b[31m" in terminal.output
        assert "Fix on your side (Consumer)" in terminal.output
        assert markdown.output.startswith(f"```\n{_FAILED_OUTPUT}```\n\n```\n\nFix Suggestions\n")

    def test_fails_when_no_class_is_found(self, configured_project: Path) -> None:
        result = CliRunner().invoke(app, ["validate-local-contracts"])

        assert result.exit_code == 1
        assert result.stderr == (
            "Error: No @contract classes found in the project. Check `exclude`, or pass"
            " --allow-empty.\n"
        )

    def test_allow_empty_passes_when_no_class_is_found(self, configured_project: Path) -> None:
        result = CliRunner().invoke(app, ["validate-local-contracts", "--allow-empty"])

        assert result.exit_code == 0
        assert result.stderr == f"No @contract classes found under {configured_project}.\n"


class TestValidatePublishedContracts:
    def test_fails_when_schemas_are_incompatible(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        _put(s3_store, _INCOMPATIBLE_PRODUCER)
        _put(s3_store, _CONSUMER)

        result = CliRunner().invoke(app, ["validate-published-contracts"])

        assert result.exit_code == 1
        assert result.output == _FAILED_OUTPUT

    def test_how_to_fix_prints_fixes_for_both_sides(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        _put(s3_store, _INCOMPATIBLE_PRODUCER)
        _put(s3_store, _CONSUMER)

        result = CliRunner().invoke(app, ["validate-published-contracts", "--how-to-fix"])

        assert "Fix on Producer side" in result.output
        assert "Fix on Consumer side" in result.output

    def test_needs_no_repository_name(self, project: Path, s3_bucket: str) -> None:
        (project / "pyproject.toml").write_text(
            f'[tool.contract-warden]\ns3_bucket = "{s3_bucket}"\n'
        )

        result = CliRunner().invoke(app, ["validate-published-contracts"])

        assert result.exit_code == 0
        assert result.stderr == "No published contracts found in the store.\n"
