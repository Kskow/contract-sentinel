from typing import Annotated

import typer

from contract_warden.adapters.git import read_git_remote
from contract_warden.cli.common import Verbose, load_project_classes
from contract_warden.config import Config
from contract_warden.factory import get_class_parser, get_store
from contract_warden.services import publish as publish_service
from contract_warden.services.publish import PublishReport


def publish_contracts(
    verbose: Verbose = False,
    allow_empty: Annotated[
        bool,
        typer.Option(
            "--allow-empty",
            help="Publish even when no @contract classes are found, removing this"
            " repository's published contracts.",
        ),
    ] = False,
) -> None:
    """Publish local schemas to the contract store."""
    config = Config.load()
    repository = config.require_repository()
    report = publish_service.publish_contracts(
        get_store(config),
        get_class_parser(repository),
        load_project_classes(config),
        repository,
        git_remote=read_git_remote(config.root),
        allow_empty=allow_empty,
    )
    _print_report(report, verbose)
    if report.failed:
        raise typer.Exit(code=1)


def _print_report(report: PublishReport, verbose: bool) -> None:
    typer.echo()
    typer.secho("Contract Publish Summary", fg=typer.colors.CYAN)
    typer.echo()
    typer.echo(f"  Published: {len(report.published)}")
    typer.echo(f"  Updated:   {len(report.updated)}")
    typer.echo(f"  Unchanged: {len(report.unchanged)}")
    typer.echo(f"  Pruned:    {len(report.pruned)}")
    typer.echo(f"  Failed:    {len(report.failed)}")

    _print_keys("Published schemas:", typer.colors.GREEN, "✓", report.published)
    _print_keys("Updated schemas:", typer.colors.YELLOW, "↻", report.updated)
    _print_keys(
        "Pruned schemas (class renamed or removed):", typer.colors.YELLOW, "~", report.pruned
    )
    if report.failed:
        typer.secho("\n  Failed operations:", fg=typer.colors.RED)
        for failure in report.failed:
            typer.echo(f"    ✗ [{failure.operation}] {failure.key}")
            typer.echo(f"      Reason: {failure.reason}")
    if verbose:
        _print_keys(
            "Unchanged schemas (skipped):", typer.colors.BRIGHT_BLACK, "-", report.unchanged
        )
    typer.echo()


def _print_keys(title: str, colour: str, icon: str, keys: list[str]) -> None:
    if keys:
        typer.secho(f"\n  {title}", fg=colour)
        for key in keys:
            typer.echo(f"    {icon} {key}")
