from pathlib import Path

from typer.testing import CliRunner

from contract_sentinel.adapters.contract_store import S3ContractStore
from contract_sentinel.cli.main import app

_ORDER_SCHEMA = """
from marshmallow import Schema, fields
from contract_sentinel import Role, contract

@contract(topic="orders", role=Role.PRODUCER)
class OrderSchema(Schema):
    id = fields.Integer(required=True)
"""

_ORDER_KEY = "orders/producer/test-repo/OrderSchema.json"
_RENAMED_KEY = "orders/producer/test-repo/OldOrderSchema.json"


class TestPublishContracts:
    def test_publishes_new_and_removes_old_contracts(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        (configured_project / "schema.py").write_text(_ORDER_SCHEMA)
        s3_store.put_file(_RENAMED_KEY, "{}")

        result = CliRunner().invoke(app, ["publish-contracts"])

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Publish Summary\n\n"
            "  Published: 1\n"
            "  Updated:   0\n"
            "  Unchanged: 0\n"
            "  Pruned:    1\n"
            "  Failed:    0\n"
            "\n  Published schemas:\n"
            f"    ✓ {_ORDER_KEY}\n"
            "\n  Pruned schemas (class renamed or removed):\n"
            f"    ~ {_RENAMED_KEY}\n"
            "\n"
        )
        assert s3_store.list_files() == [_ORDER_KEY]

    def test_lists_updated_contracts(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        (configured_project / "schema.py").write_text(_ORDER_SCHEMA)
        s3_store.put_file(_ORDER_KEY, "{}")

        result = CliRunner().invoke(app, ["publish-contracts"])

        assert f"\n  Updated schemas:\n    ↻ {_ORDER_KEY}\n" in result.output

    def test_lists_unchanged_contracts_only_when_verbose(self, configured_project: Path) -> None:
        (configured_project / "schema.py").write_text(_ORDER_SCHEMA)
        CliRunner().invoke(app, ["publish-contracts"])

        default = CliRunner().invoke(app, ["publish-contracts"])
        verbose = CliRunner().invoke(app, ["publish-contracts", "--verbose"])

        assert _ORDER_KEY not in default.output
        assert f"\n  Unchanged schemas (skipped):\n    - {_ORDER_KEY}\n" in verbose.output

    def test_exits_one_when_a_class_cannot_be_parsed(self, configured_project: Path) -> None:
        (configured_project / "schema.py").write_text(_ORDER_SCHEMA.replace("(Schema)", ""))

        result = CliRunner().invoke(app, ["publish-contracts"])

        assert result.exit_code == 1
        assert result.output.endswith(
            "\n  Failed operations:\n"
            "    ✗ [publish] OrderSchema\n"
            "      Reason: Cannot detect schema framework for 'OrderSchema'."
            " Supported frameworks: marshmallow.\n"
            "\n"
        )

    def test_keeps_published_contracts_when_no_class_is_found(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        s3_store.put_file(_ORDER_KEY, "{}")

        result = CliRunner().invoke(app, ["publish-contracts"])

        assert result.exit_code == 1
        assert result.stderr.startswith("Error: No @contract classes found in the project")
        assert s3_store.list_files() == [_ORDER_KEY]

    def test_allow_empty_removes_published_contracts(
        self, configured_project: Path, s3_store: S3ContractStore
    ) -> None:
        s3_store.put_file(_ORDER_KEY, "{}")

        result = CliRunner().invoke(app, ["publish-contracts", "--allow-empty"])

        assert result.exit_code == 0
        assert s3_store.list_files() == []
