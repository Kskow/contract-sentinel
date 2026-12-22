from typing import Annotated

import typer

from contract_warden import __version__
from contract_warden.cli.common import ContractWardenGroup
from contract_warden.cli.publish import publish_contracts
from contract_warden.cli.validate import validate_local_contracts, validate_published_contracts

app = typer.Typer(name="contract-warden", cls=ContractWardenGroup)
app.command()(validate_local_contracts)
app.command()(validate_published_contracts)
app.command()(publish_contracts)


def _print_version(is_requested: bool) -> None:
    if is_requested:
        typer.echo(f"contract-warden {__version__}")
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
    """Contract Warden — schema contract validation."""
