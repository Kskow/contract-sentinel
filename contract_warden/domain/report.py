from dataclasses import dataclass
from enum import StrEnum

from contract_warden.domain.rules.violation import Severity, Violation


class ValidationStatus(StrEnum):
    PASSED = "PASSED"
    FAILED = "FAILED"


@dataclass
class PairViolations:
    """Violations between one producer and one consumer."""

    producer_id: str | None
    consumer_id: str | None
    violations: list[Violation]

    @property
    def critical_violations(self) -> list[Violation]:
        return [item for item in self.violations if item.severity is Severity.CRITICAL]


@dataclass
class ContractReport:
    """Validation result of one topic. Warnings alone do not fail it."""

    topic: str
    pairs: list[PairViolations]

    @property
    def status(self) -> ValidationStatus:
        has_failed = any(pair.critical_violations for pair in self.pairs)
        return ValidationStatus.FAILED if has_failed else ValidationStatus.PASSED


@dataclass
class ValidationReport:
    contracts: list[ContractReport]

    @property
    def status(self) -> ValidationStatus:
        has_failed = ValidationStatus.FAILED in [contract.status for contract in self.contracts]
        return ValidationStatus.FAILED if has_failed else ValidationStatus.PASSED
