from __future__ import annotations

from typing import TYPE_CHECKING

from typer.testing import CliRunner

from contract_sentinel.cli.main import app

if TYPE_CHECKING:
    from pathlib import Path

    from contract_sentinel.adapters.contract_store import S3ContractStore


_PRODUCER_SRC = """\
import marshmallow as ma
from contract_sentinel import contract, Role

@contract(topic="orders", role=Role.PRODUCER)
class OrderSchema(ma.Schema):
    id = ma.fields.Integer(required=True)
"""


_PRODUCER_SRC_UPDATED = """\
import marshmallow as ma
from contract_sentinel import contract, Role

@contract(topic="orders", role=Role.PRODUCER)
class OrderSchema(ma.Schema):
    id = ma.fields.Integer(required=True)
    name = ma.fields.String()
"""


_PRODUCER_SRC_RENAMED = """\
import marshmallow as ma
from contract_sentinel import contract, Role

@contract(topic="orders", role=Role.PRODUCER)
class OrderSchemaV2(ma.Schema):
    id = ma.fields.Integer(required=True)
"""


_BROKEN_SCHEMA_SRC = """\
from contract_sentinel import contract, Role

@contract(topic="orders", role=Role.PRODUCER)
class BrokenSchema:
    pass
"""


class TestPublishContracts:
    def test_publishes_new_schemas_on_first_run(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        (tmp_path / "schema.py").write_text(_PRODUCER_SRC)

        result = CliRunner().invoke(
            app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env
        )

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Publish Summary\n\n"
            "  Published: 1\n"
            "  Updated:   0\n"
            "  Unchanged: 0\n"
            "  Pruned:    0\n"
            "  Failed:    0\n"
            "\n  Published schemas:\n"
            "    ✓ orders/producer/test-repo/OrderSchema.json\n"
            "\n"
        )

        assert s3_store.get_file("orders/producer/test-repo/OrderSchema.json") is not None

    def test_second_run_is_idempotent(
        self,
        tmp_path: Path,
        cli_env: dict[str, str],
    ) -> None:
        (tmp_path / "schema.py").write_text(_PRODUCER_SRC)
        runner = CliRunner()
        runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        result = runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Publish Summary\n\n"
            "  Published: 0\n"
            "  Updated:   0\n"
            "  Unchanged: 1\n"
            "  Pruned:    0\n"
            "  Failed:    0\n"
            "\n"
        )

    def test_updates_schema_when_content_changes(
        self,
        tmp_path: Path,
        cli_env: dict[str, str],
    ) -> None:
        schema_file = tmp_path / "schema.py"
        schema_file.write_text(_PRODUCER_SRC)
        runner = CliRunner()
        runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        schema_file.write_text(_PRODUCER_SRC_UPDATED)
        result = runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Publish Summary\n\n"
            "  Published: 0\n"
            "  Updated:   1\n"
            "  Unchanged: 0\n"
            "  Pruned:    0\n"
            "  Failed:    0\n"
            "\n  Updated schemas:\n"
            "    ↻ orders/producer/test-repo/OrderSchema.json\n"
            "\n"
        )

    def test_parse_failure_is_reported_exits_one_and_writes_nothing(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        (tmp_path / "schema.py").write_text(_BROKEN_SCHEMA_SRC)

        result = CliRunner().invoke(
            app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env
        )

        assert result.exit_code == 1
        assert result.output == (
            "\nContract Publish Summary\n\n"
            "  Published: 0\n"
            "  Updated:   0\n"
            "  Unchanged: 0\n"
            "  Pruned:    0\n"
            "  Failed:    1\n"
            "\n  Failed operations:\n"
            "    ✗ [publish] BrokenSchema\n"
            "      Reason: Cannot detect schema framework for 'BrokenSchema'."
            " Supported frameworks: marshmallow.\n"
            "\n"
        )

        assert s3_store.get_file("orders/producer/test-repo/BrokenSchema.json") is None

    def test_import_failure_aborts_without_pruning_published_contracts(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        schema_file = tmp_path / "schema.py"
        schema_file.write_text(_PRODUCER_SRC)
        runner = CliRunner()
        runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        schema_file.write_text("import not_installed_package\n" + _PRODUCER_SRC)
        result = runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        assert result.exit_code == 1
        assert result.output == (
            "Error: Could not import 1 file(s); fix them or add them to `exclude`:\n"
            "  schema.py: ModuleNotFoundError: No module named 'not_installed_package'\n"
        )
        assert s3_store.get_file("orders/producer/test-repo/OrderSchema.json") is not None

    def test_verbose_flag_reveals_unchanged_schemas(
        self,
        tmp_path: Path,
        cli_env: dict[str, str],
    ) -> None:
        (tmp_path / "schema.py").write_text(_PRODUCER_SRC)
        runner = CliRunner()

        runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        result = runner.invoke(
            app, ["publish-contracts", "--path", str(tmp_path), "--verbose"], env=cli_env
        )

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Publish Summary\n\n"
            "  Published: 0\n"
            "  Updated:   0\n"
            "  Unchanged: 1\n"
            "  Pruned:    0\n"
            "  Failed:    0\n"
            "\n  Unchanged schemas (skipped):\n"
            "    - orders/producer/test-repo/OrderSchema.json\n"
            "\n"
        )

    def test_prune_removes_stale_key_when_class_is_renamed(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        schema_file = tmp_path / "schema.py"
        schema_file.write_text(_PRODUCER_SRC)
        runner = CliRunner()
        runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        schema_file.write_text(_PRODUCER_SRC_RENAMED)
        result = runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        assert result.exit_code == 0
        assert result.output == (
            "\nContract Publish Summary\n\n"
            "  Published: 1\n"
            "  Updated:   0\n"
            "  Unchanged: 0\n"
            "  Pruned:    1\n"
            "  Failed:    0\n"
            "\n  Published schemas:\n"
            "    ✓ orders/producer/test-repo/OrderSchemaV2.json\n"
            "\n  Pruned schemas (class renamed or removed):\n"
            "    ~ orders/producer/test-repo/OrderSchema.json\n"
            "\n"
        )
        assert s3_store.get_file("orders/producer/test-repo/OrderSchema.json") is None
        assert s3_store.get_file("orders/producer/test-repo/OrderSchemaV2.json") is not None

    def test_empty_scan_fails_and_keeps_published_contracts(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        (tmp_path / "schemas").mkdir()
        (tmp_path / "schemas" / "schema.py").write_text(_PRODUCER_SRC)
        runner = CliRunner()
        runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        result = runner.invoke(app, ["publish-contracts", "--path", str(empty_dir)], env=cli_env)

        assert result.exit_code == 1
        assert result.output == (
            "Error: No @contract classes found under --path, so publishing would remove every"
            " contract 'test-repo' has published. Check --path, or pass --allow-empty to remove"
            " them.\n"
        )
        assert s3_store.get_file("orders/producer/test-repo/OrderSchema.json") is not None

    def test_allow_empty_removes_every_published_contract(
        self,
        tmp_path: Path,
        s3_store: S3ContractStore,
        cli_env: dict[str, str],
    ) -> None:
        schema_file = tmp_path / "schema.py"
        schema_file.write_text(_PRODUCER_SRC)
        runner = CliRunner()
        runner.invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=cli_env)

        schema_file.unlink()
        result = runner.invoke(
            app, ["publish-contracts", "--path", str(tmp_path), "--allow-empty"], env=cli_env
        )

        assert result.exit_code == 0
        assert s3_store.get_file("orders/producer/test-repo/OrderSchema.json") is None

    def test_exits_with_error_when_no_repository_is_configured(
        self, tmp_path: Path, cli_env: dict[str, str]
    ) -> None:
        env = {**cli_env, "SENTINEL_REPOSITORY": ""}

        result = CliRunner().invoke(app, ["publish-contracts", "--path", str(tmp_path)], env=env)

        assert result.exit_code == 1
        assert result.output == (
            "Error: set 'repository' in [tool.sentinel] in pyproject.toml or via the"
            " SENTINEL_REPOSITORY env var\n"
        )
