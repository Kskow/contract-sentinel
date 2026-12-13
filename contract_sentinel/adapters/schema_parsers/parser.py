from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import (
        ContractField,
        ContractSchema,
        UnknownFieldBehaviour,
    )


class ResolvedFieldType(NamedTuple):
    """The type-dependent part of a ContractField; see ContractField for each attribute."""

    type: str
    allowed_values: list[Any] | None = None
    fields: list[ContractField] | None = None
    unknown: UnknownFieldBehaviour | None = None
    items: ContractField | None = None
    values: ContractField | None = None


class SchemaParser(ABC):
    """Abstract parser that converts a decorated schema class into a ContractSchema.

    Each framework implementation (Marshmallow, Pydantic, …) subclasses this.
    The service layer calls ``parse`` without knowing which framework is in use.
    """

    @abstractmethod
    def parse(self, cls: type) -> ContractSchema:
        """Introspect *cls* and return its canonical ContractSchema representation."""
        ...
