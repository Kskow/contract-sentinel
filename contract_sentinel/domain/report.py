from __future__ import annotations

import dataclasses
from enum import StrEnum
from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.violation import Severity

if TYPE_CHECKING:
    from contract_sentinel.domain.rules.violation import Violation


class ValidationStatus(StrEnum):
    PASSED = "PASSED"
    FAILED = "FAILED"


@dataclasses.dataclass
class PairViolations:
    """Violations produced by a single producer/consumer pair."""

    producer_id: str | None
    consumer_id: str | None
    violations: list[Violation]

    @property
    def critical_violations(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == Severity.CRITICAL]


@dataclasses.dataclass
class ContractReport:
    """Validation result for a single topic group, broken down by pair."""

    topic: str
    pairs: list[PairViolations]

    @property
    def status(self) -> ValidationStatus:
        """FAILED when at least one CRITICAL violation exists; WARNING-only stays PASSED."""
        if any(pair.critical_violations for pair in self.pairs):
            return ValidationStatus.FAILED
        return ValidationStatus.PASSED


@dataclasses.dataclass
class ValidationReport:
    """Aggregated result across all validated topic groups."""

    contracts: list[ContractReport]

    @property
    def status(self) -> ValidationStatus:
        """FAILED when at least one ContractReport is FAILED."""
        if any(contract.status == ValidationStatus.FAILED for contract in self.contracts):
            return ValidationStatus.FAILED
        return ValidationStatus.PASSED
