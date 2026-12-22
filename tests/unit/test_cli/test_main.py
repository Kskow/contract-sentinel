from typer.testing import CliRunner

from contract_sentinel import __version__
from contract_sentinel.cli.main import app


class TestMain:
    def test_prints_the_version(self) -> None:
        result = CliRunner().invoke(app, ["--version"])

        assert result.output == f"contract-sentinel {__version__}\n"
