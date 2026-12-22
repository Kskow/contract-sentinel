from typer.testing import CliRunner

from contract_warden import __version__
from contract_warden.cli.main import app


class TestMain:
    def test_prints_the_version(self) -> None:
        result = CliRunner().invoke(app, ["--version"])

        assert result.output == f"contract-warden {__version__}\n"
