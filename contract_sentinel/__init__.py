from importlib.metadata import version

from contract_sentinel.domain.participant import Role, contract

__version__ = version("contract-sentinel")

__all__ = ["Role", "contract"]
