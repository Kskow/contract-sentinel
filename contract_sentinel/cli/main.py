from typing import Annotated

import typer

from contract_sentinel import __version__
from contract_sentinel.cli.common import SentinelGroup
from contract_sentinel.cli.publish import publish_contracts
from contract_sentinel.cli.validate import validate_local_contracts, validate_published_contracts

app = typer.Typer(name="sentinel", cls=SentinelGroup)
app.command()(validate_local_contracts)
app.command()(validate_published_contracts)
app.command()(publish_contracts)


def _print_version(is_requested: bool) -> None:
    if is_requested:
        typer.echo(f"contract-sentinel {__version__}")
        raise typer.Exit


@app.callback()
def main(
    _version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_print_version, is_eager=True, help="Show the version and exit."
        ),
    ] = False,
) -> None:
    """Contract Sentinel — schema contract validation."""
