from __future__ import annotations

import sys
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from contract_sentinel.config import Config
from contract_sentinel.domain.errors import SentinelError
from contract_sentinel.domain.loader import load_marked_classes
from contract_sentinel.domain.report import ValidationStatus
from contract_sentinel.factory import get_parser, get_store
from contract_sentinel.services.validate import (
    validate_local_contracts as service_validate_local_contracts,
)
from contract_sentinel.services.validate import (
    validate_published_contracts as service_validate_published_contracts,
)

if TYPE_CHECKING:
    from contract_sentinel.domain.report import PairViolations, ValidationReport

DryRun = Annotated[bool, typer.Option("--dry-run", help="Print the report but always exit 0.")]
Verbose = Annotated[
    bool, typer.Option("--verbose", help="Show all contracts, including passed ones.")
]
HowToFix = Annotated[
    bool,
    typer.Option("--how-to-fix", help="Show copy-paste fix suggestions for each failing pair."),
]
Markdown = Annotated[
    bool,
    typer.Option("--markdown", help="Format output as Markdown for use as a PR comment."),
]


def validate_local_contracts(
    path: Annotated[
        Path,
        typer.Option("--path", help="Directory to scan for @contract classes."),
    ] = Path("."),
    dry_run: DryRun = False,
    verbose: Verbose = False,
    how_to_fix: HowToFix = False,
    markdown: Markdown = False,
    allow_empty: Annotated[
        bool,
        typer.Option("--allow-empty", help="Pass when no @contract classes are found."),
    ] = False,
) -> None:
    """Validate local schemas against their published counterparts."""
    # Insert cwd so that project-relative imports inside schema files resolve correctly.
    cwd = str(Path.cwd())
    if cwd not in sys.path:
        sys.path.insert(0, cwd)

    try:
        config = Config.load()
        repository = config.require_repository()
        loader = partial(load_marked_classes, path.resolve(), exclude=config.exclude)
        store = get_store(config)
        report = service_validate_local_contracts(
            store, get_parser, loader, repository, allow_empty=allow_empty
        )
    except SentinelError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if not report.contracts:
        typer.echo(f"No @contract classes found under {path.resolve()}.", err=True)
    _print_and_exit(report, repository, dry_run, verbose, how_to_fix, markdown)


def validate_published_contracts(
    dry_run: DryRun = False,
    verbose: Verbose = False,
    how_to_fix: HowToFix = False,
    markdown: Markdown = False,
) -> None:
    """Validate all published contracts against each other."""
    try:
        report = service_validate_published_contracts(get_store(Config.load()))
    except SentinelError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if not report.contracts:
        typer.echo("No published contracts found in the store.", err=True)
    _print_and_exit(report, None, dry_run, verbose, how_to_fix, markdown)


def _print_and_exit(
    report: ValidationReport,
    local_name: str | None,
    dry_run: bool,
    verbose: bool,
    how_to_fix: bool,
    markdown: bool,
) -> None:
    print_validation_report(report, verbose=verbose, markdown=markdown)
    if how_to_fix:
        print_fix_suggestions(report, local_name, markdown=markdown)

    if not dry_run and report.status == ValidationStatus.FAILED:
        raise typer.Exit(code=1)


def print_validation_report(
    report: ValidationReport, *, verbose: bool = False, markdown: bool = False
) -> None:
    """Print a ValidationReport to stdout in a human-readable format."""
    header = _red_if_failed(f"Contract Validation — {report.status}", report.status, markdown)
    lines = ["", header, ""]

    for contract in report.contracts:
        if not verbose and contract.status == ValidationStatus.PASSED:
            continue

        icon = "✗" if contract.status == ValidationStatus.FAILED else "✓"
        lines.append(_red_if_failed(f"  {icon}  {contract.topic}", contract.status, markdown))

        for pair in contract.pairs:
            if not verbose and not pair.violations:
                continue
            lines.append(f"       {_pair_title(pair)}")
            for violation in pair.violations:
                # Topic-level violations (COUNTERPART_MISMATCH) have no field path.
                location = f" @ {violation.field_path}" if violation.field_path else ""
                lines.append(f"         [{violation.severity}] {violation.rule}{location}")
                lines.append(f"         {violation.message}")

    lines.append("")
    _echo(lines, markdown)


def print_fix_suggestions(
    report: ValidationReport, local_name: str | None, *, markdown: bool = False
) -> None:
    """Print numbered fixes for every pair with CRITICAL violations. No-op when there are none."""
    lines: list[str] = []

    for contract in report.contracts:
        failing = [pair for pair in contract.pairs if pair.critical_violations]
        if failing:
            lines.append(f"  {contract.topic}")

        for pair in failing:
            critical = pair.critical_violations
            lines += ["", f"       {_pair_title(pair)}", ""]
            for role, schema_id, fixes in (
                ("Producer", pair.producer_id, [v.producer_fix for v in critical]),
                ("Consumer", pair.consumer_id, [v.consumer_fix for v in critical]),
            ):
                lines += [f"         {_fix_label(role, schema_id, local_name)}", ""]
                lines.extend(f"           {number}. {fix}" for number, fix in enumerate(fixes, 1))
                lines.append("")

    if lines:
        _echo(["", "Fix Suggestions", "", *lines, ""], markdown)


def _pair_title(pair: PairViolations) -> str:
    return f"{pair.producer_id or '(none)'} vs {pair.consumer_id or '(none)'}"


def _fix_label(role: str, schema_id: str | None, local_name: str | None) -> str:
    """Tell the reader which side of the pair is theirs; schema ids are ``<repository>/<class>``."""
    if local_name is None:
        side = f"{role} side"
    elif schema_id is not None and schema_id.rsplit("/", 1)[0] == local_name:
        side = f"your side ({role})"
    else:
        side = f"their side ({role})"
    return f"Fix on {side} — copy & paste to your agent:"


def _red_if_failed(text: str, status: ValidationStatus, markdown: bool) -> str:
    if markdown or status == ValidationStatus.PASSED:
        return text
    return typer.style(text, fg=typer.colors.RED)


def _echo(lines: list[str], markdown: bool) -> None:
    text = "\n".join(lines)
    typer.echo(f"```\n{text}\n```\n" if markdown else text)
