from abc import ABC, abstractmethod

from contract_sentinel.domain.schema import ContractSchema


class SchemaParser(ABC):
    """Turns the schema classes of one framework into contracts."""

    @abstractmethod
    def parse(self, cls: type) -> ContractSchema: ...
