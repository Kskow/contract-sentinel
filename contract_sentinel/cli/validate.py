from typing import Annotated

import typer

from contract_sentinel.cli.common import Verbose, load_project_classes
from contract_sentinel.config import Config
from contract_sentinel.domain.report import PairViolations, ValidationReport, ValidationStatus
from contract_sentinel.factory import get_class_parser, get_store
from contract_sentinel.services import validate as validate_service

DryRun = Annotated[bool, typer.Option("--dry-run", help="Print the report but always exit 0.")]
HowToFix = Annotated[
    bool,
    typer.Option("--how-to-fix", help="Show copy-paste fix suggestions for each failing pair."),
]
Markdown = Annotated[
    bool,
    typer.Option("--markdown", help="Format output as Markdown for use as a PR comment."),
]


def validate_local_contracts(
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
    config = Config.load()
    repository = config.require_repository()
    report = validate_service.validate_local_contracts(
        get_store(config),
        get_class_parser(repository),
        load_project_classes(config),
        repository,
        allow_empty=allow_empty,
    )
    if not report.contracts:
        typer.echo(f"No @contract classes found under {config.root}.", err=True)
    print_validation_report(report, verbose=verbose, markdown=markdown)
    if how_to_fix:
        print_fix_suggestions(report, repository, markdown=markdown)
    _exit_if_failed(report, dry_run)


def validate_published_contracts(
    dry_run: DryRun = False,
    verbose: Verbose = False,
    how_to_fix: HowToFix = False,
    markdown: Markdown = False,
) -> None:
    """Validate all published contracts against each other."""
    report = validate_service.validate_published_contracts(get_store(Config.load()))
    if not report.contracts:
        typer.echo("No published contracts found in the store.", err=True)
    print_validation_report(report, verbose=verbose, markdown=markdown)
    if how_to_fix:
        print_fix_suggestions(report, None, markdown=markdown)
    _exit_if_failed(report, dry_run)


def _exit_if_failed(report: ValidationReport, dry_run: bool) -> None:
    if report.status is ValidationStatus.FAILED and not dry_run:
        raise typer.Exit(code=1)


def print_validation_report(
    report: ValidationReport, *, verbose: bool = False, markdown: bool = False
) -> None:
    """Print every violation; passed contracts and pairs are listed only with *verbose*."""
    title = f"Contract Validation — {report.status}"
    lines = ["", _colour(title, report.status, markdown), ""]

    for contract in report.contracts:
        has_violations = any(pair.violations for pair in contract.pairs)
        if not has_violations and not verbose:
            continue
        icon = "✗" if contract.status is ValidationStatus.FAILED else "✓"
        lines.append(_colour(f"  {icon}  {contract.topic}", contract.status, markdown))

        for pair in contract.pairs:
            if pair.violations or verbose:
                lines.append(f"       {_pair_title(pair)}")
            for violation in pair.violations:
                location = f" @ {violation.field_path}" if violation.field_path else ""
                lines.append(f"         [{violation.severity}] {violation.rule}{location}")
                lines.append(f"         {violation.message}")

    _print_lines([*lines, ""], markdown)


def print_fix_suggestions(
    report: ValidationReport, local_name: str | None, *, markdown: bool = False
) -> None:
    """Print numbered fixes for both sides of every failing pair."""
    if report.status is ValidationStatus.PASSED:
        return
    lines = ["", "Fix Suggestions", ""]

    for contract in report.contracts:
        if contract.status is ValidationStatus.PASSED:
            continue
        lines.append(f"  {contract.topic}")
        for pair in contract.pairs:
            violations = pair.critical_violations
            if not violations:
                continue
            producer_fixes = [violation.producer_fix for violation in violations]
            consumer_fixes = [violation.consumer_fix for violation in violations]
            lines += ["", f"       {_pair_title(pair)}", ""]
            lines += _fix_lines("Producer", pair.producer_id, local_name, producer_fixes)
            lines += _fix_lines("Consumer", pair.consumer_id, local_name, consumer_fixes)

    _print_lines([*lines, ""], markdown)


def _fix_lines(
    role: str, schema_id: str | None, local_name: str | None, fixes: list[str]
) -> list[str]:
    if local_name is None:
        side = f"{role} side"
    elif schema_id is not None and schema_id.startswith(f"{local_name}/"):
        side = f"your side ({role})"
    else:
        side = f"their side ({role})"

    lines = [f"         Fix on {side} — copy & paste to your agent:", ""]
    for number, fix in enumerate(fixes, start=1):
        lines.append(f"           {number}. {fix}")
    return [*lines, ""]


def _pair_title(pair: PairViolations) -> str:
    return f"{pair.producer_id or '(none)'} vs {pair.consumer_id or '(none)'}"


def _colour(text: str, status: ValidationStatus, markdown: bool) -> str:
    if status is ValidationStatus.FAILED and not markdown:
        return typer.style(text, fg=typer.colors.RED)
    return text


def _print_lines(lines: list[str], markdown: bool) -> None:
    text = "\n".join(lines)
    typer.echo(f"```\n{text}\n```\n" if markdown else text)
