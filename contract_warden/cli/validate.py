from typing import Annotated

import typer

from contract_warden.cli.common import Verbose, load_project_classes
from contract_warden.config import Config
from contract_warden.domain.report import ValidationReport, ValidationStatus
from contract_warden.domain.rules.safe_plan import get_safe_plan
from contract_warden.domain.rules.violation import Severity
from contract_warden.factory import get_class_parser, get_store
from contract_warden.services import validate as validate_service

DryRun = Annotated[bool, typer.Option("--dry-run", help="Print the report but always exit 0.")]
Markdown = Annotated[
    bool,
    typer.Option("--markdown", help="Format output as Markdown for use as a PR comment."),
]

_TERMINAL = {
    ValidationStatus.PASSED: typer.style("✓", fg=typer.colors.GREEN),
    ValidationStatus.FAILED: typer.style("✗", fg=typer.colors.RED),
    Severity.CRITICAL: typer.style("✗", fg=typer.colors.RED),
    Severity.WARNING: typer.style("!", fg=typer.colors.YELLOW),
    "topic": "{icon}  {topic}",
    "pair": "   {pair}",
    "violation": "     {icon}  {message}  " + typer.style("[{rule}]", fg=typer.colors.BRIGHT_BLACK),
    "plan": "\n        Safe plan: {plan}",
}
_MARKDOWN = {
    ValidationStatus.PASSED: "✅",
    ValidationStatus.FAILED: "❌",
    Severity.CRITICAL: "❌",
    Severity.WARNING: "⚠️",
    "topic": "#### {icon} {topic}",
    "pair": "**{pair}**",
    "violation": "- {icon} {message} `{rule}`",
    "plan": "\n  - **Safe plan:** {plan}",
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
    layout = _MARKDOWN if markdown else _TERMINAL
    blocks = []
    severities = []
    for contract in report.contracts:
        pairs = [pair for pair in contract.pairs if pair.violations or verbose]
        if pairs:
            icon = layout[contract.status]
            blocks.append(layout["topic"].format(icon=icon, topic=contract.topic))

        for pair in pairs:
            schema_ids = [item for item in [pair.producer_id, pair.consumer_id] if item]
            blocks.append(layout["pair"].format(pair=" → ".join(schema_ids)))
            producer_changed = str(pair.producer_id).startswith(f"{repository}/")

            for violation in pair.violations:
                severities.append(violation.severity)
                block = layout["violation"].format(
                    icon=layout[violation.severity], message=violation.message, rule=violation.rule
                )
                if violation.severity is Severity.CRITICAL:
                    plan = get_safe_plan(violation.rule, producer_changed=producer_changed)
                    block += layout["plan"].format(plan=plan)
                blocks.append(block)

    title = f"Contract Validation — {report.status}"
    if markdown:
        title = f"### {layout[report.status]} Contract validation {report.status.lower()}"
    breaking_changes = _count(severities.count(Severity.CRITICAL), "breaking change")
    warnings = _count(severities.count(Severity.WARNING), "warning")
    text = "\n\n".join([f"{title}\n{breaking_changes}, {warnings}", *blocks])
    typer.echo(f"\n{text}\n")


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
