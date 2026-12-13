from __future__ import annotations

from importlib.metadata import version
from typing import Annotated

import typer

from contract_sentinel.cli.publish import publish_contracts
from contract_sentinel.cli.validate import validate_local_contracts, validate_published_contracts

app = typer.Typer(name="sentinel", help="Contract Sentinel — schema contract validation.")
app.command("validate-local-contracts")(validate_local_contracts)
app.command("validate-published-contracts")(validate_published_contracts)
app.command("publish-contracts")(publish_contracts)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"contract-sentinel {version('contract-sentinel')}")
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
