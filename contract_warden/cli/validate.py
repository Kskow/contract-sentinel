from typing import Annotated

import typer

from contract_warden.cli.common import Verbose, load_project_classes
from contract_warden.config import Config
from contract_warden.domain.report import PairViolations, ValidationReport, ValidationStatus
from contract_warden.domain.rules.safe_plan import get_safe_plan
from contract_warden.domain.rules.violation import Severity
from contract_warden.factory import get_class_parser, get_store
from contract_warden.services import validate as validate_service

DryRun = Annotated[bool, typer.Option("--dry-run", help="Print the report but always exit 0.")]
Markdown = Annotated[
    bool,
    typer.Option("--markdown", help="Format output as Markdown for use as a PR comment."),
]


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
    """Print violations and unread fields; anything else is listed only with *verbose*.

    Breaking changes come with a safe plan for *repository*, the side that changed.
    """
    title = f"Contract Validation — {report.status}"
    lines = ["", _colour(title, report.status, markdown), ""]

    for contract in report.contracts:
        has_violations = any(pair.violations for pair in contract.pairs)
        if not has_violations and not contract.unread_fields and not verbose:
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
                if violation.severity is Severity.CRITICAL:
                    producer_changed = str(pair.producer_id).startswith(f"{repository}/")
                    plan = get_safe_plan(violation.rule, producer_changed=producer_changed)
                    lines.append(f"         Safe plan: {plan}")

        if contract.unread_fields:
            names = ", ".join(contract.unread_fields)
            lines.append(f"       No published consumer reads: {names}")
        lines.append("")

    _print_lines(lines, markdown)


def _pair_title(pair: PairViolations) -> str:
    return f"{pair.producer_id or '(none)'} vs {pair.consumer_id or '(none)'}"


def _colour(text: str, status: ValidationStatus, markdown: bool) -> str:
    if status is ValidationStatus.FAILED and not markdown:
        return typer.style(text, fg=typer.colors.RED)
    return text


def _print_lines(lines: list[str], markdown: bool) -> None:
    text = "\n".join(lines)
    typer.echo(f"```\n{text}\n```\n" if markdown else text)
