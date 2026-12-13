from __future__ import annotations

from importlib.metadata import version

from typer.testing import CliRunner

from contract_sentinel.cli.main import app


class TestMain:
    def test_version_prints_the_installed_version(self) -> None:
        result = CliRunner().invoke(app, ["--version"])

        assert result.exit_code == 0
        assert result.output == f"contract-sentinel {version('contract-sentinel')}\n"
