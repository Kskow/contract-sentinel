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
    type: str
    # Set for objects and arrays of objects (nested schemas).
    fields: list[ContractField] | None = None
    unknown: UnknownFieldBehaviour | None = None
    # Extras compared by MetadataMismatchRule (allowed_values, item_type, key_type, value_type).
    metadata: dict[str, Any] | None = None


class SchemaParser(ABC):
    """Abstract parser that converts a decorated schema class into a ContractSchema.

    Each framework implementation (Marshmallow, Pydantic, …) subclasses this.
    The service layer calls ``parse`` without knowing which framework is in use.
    """

    @abstractmethod
    def parse(self, cls: type) -> ContractSchema:
        """Introspect *cls* and return its canonical ContractSchema representation."""
        ...
