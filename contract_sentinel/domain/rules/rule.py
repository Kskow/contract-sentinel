from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from contract_sentinel.domain.report import FixSuggestion
    from contract_sentinel.domain.rules.violation import Violation
    from contract_sentinel.domain.schema import ContractField


class RuleName(StrEnum):
    TYPE_MISMATCH = "TYPE_MISMATCH"
    MISSING_FIELD = "MISSING_FIELD"
    REQUIREMENT_MISMATCH = "REQUIREMENT_MISMATCH"
    NULLABILITY_MISMATCH = "NULLABILITY_MISMATCH"
    STRUCTURE_MISMATCH = "STRUCTURE_MISMATCH"
    UNDECLARED_FIELD = "UNDECLARED_FIELD"
    COUNTERPART_MISMATCH = "COUNTERPART_MISMATCH"
    METADATA_ALLOWED_VALUES_MISMATCH = "METADATA_ALLOWED_VALUES_MISMATCH"
    METADATA_KEY_MISMATCH = "METADATA_KEY_MISMATCH"


class Rule(ABC):
    """Rule that compares a field declared by both the producer and the consumer.

    Fields declared by only one side are handled by ``MissingFieldRule`` (consumer-only)
    and ``UndeclaredFieldRule`` (producer-only), which the engine calls separately.
    """

    @abstractmethod
    def check(self, producer: ContractField, consumer: ContractField) -> list[Violation]: ...

    def suggest_fix(self, violation: Violation) -> FixSuggestion | None:
        return None
