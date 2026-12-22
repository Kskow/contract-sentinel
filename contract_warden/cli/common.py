import sys
from typing import Annotated

import typer
from typer.core import TyperGroup

from contract_warden.adapters.class_loader import load_marked_classes
from contract_warden.config import Config
from contract_warden.domain.errors import ContractWardenError

Verbose = Annotated[bool, typer.Option("--verbose", help="Also list unchanged / passed contracts.")]


class ContractWardenGroup(TyperGroup):
    """Prints a ContractWardenError from any command as one line, instead of a traceback."""

    def invoke(self, ctx: typer.Context) -> None:  # ty: ignore[incompatible-method-override]
        try:
            super().invoke(ctx)
        except ContractWardenError as error:
            typer.echo(f"Error: {error}", err=True)
            raise typer.Exit(code=1) from error


def load_project_classes(config: Config) -> list[type]:
    """Return the @contract classes; their files import project modules as when the project runs."""
    sys.path.insert(0, str(config.root))
    return load_marked_classes(config.root, config.exclude)
