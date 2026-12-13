from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

from contract_sentinel.domain.report import FixSuggestionsReport, TopicFixSuggestions
from contract_sentinel.domain.rules.violation import Severity

if TYPE_CHECKING:
    from contract_sentinel.domain.report import ContractReport, PairViolations, ValidationReport


@dataclasses.dataclass
class PairFixSuggestion:
    """Pre-rendered fix blocks for one producer/consumer pair."""

    producer_id: str
    consumer_id: str
    producer_suggestions: str
    consumer_suggestions: str


def generate_fix_suggestions(
    validation_report: ValidationReport,
) -> FixSuggestionsReport:
    """Transform a full validation report into a sparse FixSuggestionsReport."""
    suggestions: list[TopicFixSuggestions] = []
    for contract_report in validation_report.contracts:
        fix_report = _suggest_contract_fixes(contract_report)
        if fix_report is not None:
            suggestions.append(fix_report)
    return FixSuggestionsReport(suggestions=suggestions)


def _suggest_contract_fixes(contract_report: ContractReport) -> TopicFixSuggestions | None:
    """Build a TopicFixSuggestions for one topic — returns ``None`` if all pairs pass."""
    pairs: list[PairFixSuggestion] = []
    for pair in contract_report.pairs:
        pair_fix = suggest_fixes(pair)
        if pair_fix is not None:
            pairs.append(pair_fix)
    if not pairs:
        return None
    return TopicFixSuggestions(topic=contract_report.topic, pairs=pairs)


def suggest_fixes(pair: PairViolations) -> PairFixSuggestion | None:
    """Return fix suggestions for every CRITICAL violation in *pair*."""
    critical = [
        violation for violation in pair.violations if violation.severity == Severity.CRITICAL
    ]
    if not critical:
        return None

    # COUNTERPART_MISMATCH — the only rule that sets ids to None — is WARNING
    # severity and is excluded by the critical filter above.
    assert pair.producer_id is not None
    assert pair.consumer_id is not None

    return PairFixSuggestion(
        producer_id=pair.producer_id,
        consumer_id=pair.consumer_id,
        producer_suggestions=_build_block([violation.producer_fix for violation in critical]),
        consumer_suggestions=_build_block([violation.consumer_fix for violation in critical]),
    )


def _build_block(instructions: list[str]) -> str:
    """Assemble a numbered fix prompt block for one side of a pair."""
    return "\n".join(
        f"{number}. {instruction}" for number, instruction in enumerate(instructions, 1)
    )
