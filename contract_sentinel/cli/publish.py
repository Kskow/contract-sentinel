from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from contract_sentinel.cli.common import ScanPath, Verbose, class_loader, reports_errors
from contract_sentinel.config import Config
from contract_sentinel.factory import get_class_parser, get_store
from contract_sentinel.services.publish import publish_contracts as service_publish_contracts

if TYPE_CHECKING:
    from contract_sentinel.services.publish import PublishReport


@reports_errors
def publish_contracts(
    path: ScanPath = Path("."),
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
    report = service_publish_contracts(
        get_store(config),
        get_class_parser(repository),
        class_loader(path, config),
        repository,
        allow_empty=allow_empty,
    )
    _print_publish_report(report, verbose=verbose)
    if report.failed:
        raise typer.Exit(code=1)


def _print_publish_report(report: PublishReport, *, verbose: bool = False) -> None:
    """Print a PublishReport to stdout in a human-readable format."""
    lines = [
        "",
        typer.style("Contract Publish Summary", fg=typer.colors.CYAN),
        "",
        f"  Published: {len(report.published)}",
        f"  Updated:   {len(report.updated)}",
        f"  Unchanged: {len(report.unchanged)}",
        f"  Pruned:    {len(report.pruned)}",
        f"  Failed:    {len(report.failed)}",
    ]
    for title, colour, icon, keys in (
        ("Published schemas:", typer.colors.GREEN, "✓", report.published),
        ("Updated schemas:", typer.colors.YELLOW, "↻", report.updated),
        ("Pruned schemas (class renamed or removed):", typer.colors.YELLOW, "~", report.pruned),
    ):
        if keys:
            lines += ["", typer.style(f"  {title}", fg=colour)]
            lines += [f"    {icon} {key}" for key in keys]

    if report.failed:
        lines += ["", typer.style("  Failed operations:", fg=typer.colors.RED)]
        for failure in report.failed:
            lines.append(f"    ✗ [{failure.operation}] {failure.key}")
            lines.append(f"      Reason: {failure.reason}")

    if verbose and report.unchanged:
        lines += ["", typer.style("  Unchanged schemas (skipped):", fg=typer.colors.BRIGHT_BLACK)]
        lines += [f"    - {key}" for key in report.unchanged]

    lines.append("")
    typer.echo("\n".join(lines))
