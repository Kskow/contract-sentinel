from importlib.metadata import version

from contract_warden.domain.participant import Role, contract

__version__ = version("contract-warden")

__all__ = ["Role", "contract"]
