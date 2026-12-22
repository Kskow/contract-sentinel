from typing import Annotated

import typer

from contract_warden.cli.common import Verbose, load_project_classes
from contract_warden.config import Config
from contract_warden.domain.report import (
    ContractReport,
    PairViolations,
    ValidationReport,
    ValidationStatus,
)
from contract_warden.domain.rules.safe_plan import get_safe_plan
from contract_warden.domain.rules.violation import Severity, Violation
from contract_warden.factory import get_class_parser, get_store
from contract_warden.services import validate as validate_service

DryRun = Annotated[bool, typer.Option("--dry-run", help="Print the report but always exit 0.")]
Markdown = Annotated[
    bool,
    typer.Option("--markdown", help="Format output as Markdown for use as a PR comment."),
]

_ICONS = {
    ValidationStatus.PASSED: ("✓", typer.colors.GREEN, "✅"),
    ValidationStatus.FAILED: ("✗", typer.colors.RED, "❌"),
    Severity.CRITICAL: ("✗", typer.colors.RED, "❌"),
    Severity.WARNING: ("!", typer.colors.YELLOW, "⚠️"),
}


def validate_contracts(
    dry_run: DryRun = False,
    verbose: Verbose = False,
    markdown: Markdown = False,
    allow_empty: Annotated[
        bool,
        typer.Option("--allow-empty", help="Pass when no @contract classes are found."),
    ] = False,
) -> None:
    """Validate local schemas against their published counterparts."""
    config = Config.load()
    repository = config.require_repository()
    report = validate_service.validate_contracts(
        get_store(config),
        get_class_parser(repository),
        load_project_classes(config),
        repository,
        allow_empty=allow_empty,
    )
    if not report.contracts:
        typer.echo(f"No @contract classes found under {config.root}.", err=True)
    print_validation_report(report, repository, verbose=verbose, markdown=markdown)
    if report.status is ValidationStatus.FAILED and not dry_run:
        raise typer.Exit(code=1)


def print_validation_report(
    report: ValidationReport, repository: str, *, verbose: bool = False, markdown: bool = False
) -> None:
    """Print every violation; passed contracts and pairs are listed only with *verbose*.

    Breaking changes come with a safe plan for *repository*, the side that changed.
    """
    blocks = [_format_title(report, markdown)]
    for contract in report.contracts:
        pairs = [pair for pair in contract.pairs if pair.violations or verbose]
        if not pairs:
            continue
        blocks.append(_format_topic(contract, markdown))
        for pair in pairs:
            blocks.append(_format_pair(pair, markdown))
            for violation in pair.violations:
                blocks.append(_format_violation(violation, pair, repository, markdown))

    text = "\n\n".join(blocks)
    typer.echo(f"\n{text}\n")


def _format_title(report: ValidationReport, markdown: bool) -> str:
    breaking_changes = 0
    warnings = 0
    for contract in report.contracts:
        for pair in contract.pairs:
            breaking_changes += len(pair.critical_violations)
            warnings += len(pair.violations) - len(pair.critical_violations)
    totals = f"{_count(breaking_changes, 'breaking change')}, {_count(warnings, 'warning')}"

    _, colour, emoji = _ICONS[report.status]
    if markdown:
        return f"### {emoji} Contract validation {report.status.lower()}\n{totals}"
    title = typer.style(f"Contract Validation — {report.status}", fg=colour)
    return f"{title}\n{totals}"


def _format_topic(contract: ContractReport, markdown: bool) -> str:
    icon = _icon(contract.status, markdown)
    if markdown:
        return f"#### {icon} {contract.topic}"
    return f"{icon}  {typer.style(contract.topic, bold=True)}"


def _format_pair(pair: PairViolations, markdown: bool) -> str:
    present_ids = [schema_id for schema_id in [pair.producer_id, pair.consumer_id] if schema_id]
    title = " → ".join(present_ids)
    return f"**{title}**" if markdown else f"   {title}"


def _format_violation(
    violation: Violation, pair: PairViolations, repository: str, markdown: bool
) -> str:
    icon = _icon(violation.severity, markdown)
    if markdown:
        text = f"- {icon} {violation.message} `{violation.rule}`"
    else:
        rule = typer.style(f"[{violation.rule}]", fg=typer.colors.BRIGHT_BLACK)
        text = f"     {icon}  {violation.message}  {rule}"

    if violation.severity is not Severity.CRITICAL:
        return text
    producer_changed = str(pair.producer_id).startswith(f"{repository}/")
    plan = get_safe_plan(violation.rule, producer_changed=producer_changed)
    plan_title = "  - **Safe plan:**" if markdown else "        Safe plan:"
    return f"{text}\n{plan_title} {plan}"


def _icon(result: ValidationStatus | Severity, markdown: bool) -> str:
    symbol, colour, emoji = _ICONS[result]
    return emoji if markdown else typer.style(symbol, fg=colour)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
