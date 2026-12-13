from __future__ import annotations

from typing import TYPE_CHECKING

from contract_sentinel.domain.fix_suggestions import (
    PairFixSuggestion,
    generate_fix_suggestions,
    suggest_fixes,
)
from contract_sentinel.domain.report import (
    ContractReport,
    FixSuggestionsReport,
    PairViolations,
    TopicFixSuggestions,
    ValidationReport,
)
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity
from tests.unit.helpers import create_violation

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.violation import Violation


def _pair(
    violations: list[Violation],
    producer_id: str = "repo-a/ProducerSchema",
    consumer_id: str = "repo-b/ConsumerSchema",
) -> PairViolations:
    return PairViolations(producer_id=producer_id, consumer_id=consumer_id, violations=violations)


def _critical(number: int) -> Violation:
    return create_violation(
        RuleName.TYPE_MISMATCH,
        producer_fix=f"Producer fix {number}.",
        consumer_fix=f"Consumer fix {number}.",
    )


def _warning() -> Violation:
    return create_violation(RuleName.COUNTERPART_MISMATCH, severity=Severity.WARNING)


class TestGenerateFixSuggestions:
    def test_returns_empty_report_when_no_violations(self) -> None:
        report = ValidationReport(contracts=[ContractReport(topic="orders", pairs=[])])

        assert generate_fix_suggestions(report) == FixSuggestionsReport(suggestions=[])

    def test_keeps_only_topics_and_pairs_with_critical_violations(self) -> None:
        report = ValidationReport(
            contracts=[
                ContractReport(topic="orders", pairs=[_pair([_warning()])]),
                ContractReport(
                    topic="payments",
                    pairs=[
                        _pair([], consumer_id="svc-b/Passing"),
                        _pair([_critical(1)], consumer_id="svc-c/Failing"),
                    ],
                ),
            ]
        )

        assert generate_fix_suggestions(report) == FixSuggestionsReport(
            suggestions=[
                TopicFixSuggestions(
                    topic="payments",
                    pairs=[
                        PairFixSuggestion(
                            producer_id="repo-a/ProducerSchema",
                            consumer_id="svc-c/Failing",
                            producer_suggestions="1. Producer fix 1.",
                            consumer_suggestions="1. Consumer fix 1.",
                        )
                    ],
                )
            ]
        )


class TestSuggestFixes:
    def test_returns_none_when_violations_list_is_empty(self) -> None:
        assert suggest_fixes(_pair([])) is None

    def test_returns_none_when_all_violations_are_non_critical(self) -> None:
        assert suggest_fixes(_pair([_warning()])) is None

    def test_numbers_the_fixes_of_critical_violations_and_skips_warnings(self) -> None:
        pair = _pair([_critical(1), _warning(), _critical(2)])

        assert suggest_fixes(pair) == PairFixSuggestion(
            producer_id="repo-a/ProducerSchema",
            consumer_id="repo-b/ConsumerSchema",
            producer_suggestions="1. Producer fix 1.\n2. Producer fix 2.",
            consumer_suggestions="1. Consumer fix 1.\n2. Consumer fix 2.",
        )
