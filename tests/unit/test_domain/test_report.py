from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from contract_sentinel.domain.report import (
    ContractReport,
    PairViolations,
    ValidationReport,
    ValidationStatus,
)
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity
from tests.helpers import create_violation

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.violation import Violation

_CRITICAL = create_violation(RuleName.TYPE_MISMATCH)
_WARNING = create_violation(RuleName.COUNTERPART_MISMATCH, severity=Severity.WARNING)


def _pair(*violations: Violation, consumer_id: str | None = "svc-b/Consumer") -> PairViolations:
    return PairViolations(
        producer_id="svc-a/Producer", consumer_id=consumer_id, violations=list(violations)
    )


def _contract(*pairs: PairViolations) -> ContractReport:
    return ContractReport(topic="orders", pairs=list(pairs))


class TestPairViolations:
    def test_critical_violations_skip_warnings(self) -> None:
        assert _pair(_WARNING, _CRITICAL).critical_violations == [_CRITICAL]


class TestValidationStatus:
    @pytest.mark.parametrize(
        ("pairs", "expected"),
        [
            ([], ValidationStatus.PASSED),
            ([_pair(_WARNING)], ValidationStatus.PASSED),
            ([_pair(), _pair(_CRITICAL)], ValidationStatus.FAILED),
        ],
    )
    def test_contract_report_fails_only_on_a_critical_violation(
        self, pairs: list[PairViolations], expected: ValidationStatus
    ) -> None:
        assert _contract(*pairs).status == expected

    @pytest.mark.parametrize(
        ("contracts", "expected"),
        [
            ([], ValidationStatus.PASSED),
            ([_contract()], ValidationStatus.PASSED),
            ([_contract(), _contract(_pair(_CRITICAL))], ValidationStatus.FAILED),
        ],
    )
    def test_validation_report_fails_when_any_contract_fails(
        self, contracts: list[ContractReport], expected: ValidationStatus
    ) -> None:
        assert ValidationReport(contracts=contracts).status == expected


class TestValidationReportToDict:
    def test_serialises_nested_contracts_pairs_and_statuses(self) -> None:
        report = ValidationReport(contracts=[_contract(_pair(_CRITICAL, consumer_id=None))])

        assert report.to_dict() == {
            "status": "FAILED",
            "contracts": [
                {
                    "topic": "orders",
                    "status": "FAILED",
                    "pairs": [
                        {
                            "producer_id": "svc-a/Producer",
                            "consumer_id": None,
                            "violations": [_CRITICAL.to_dict()],
                        }
                    ],
                }
            ],
        }
