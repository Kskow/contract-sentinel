class SentinelError(Exception):
    """Base for errors the CLI reports as a one-line message instead of a traceback."""


class UnsupportedFrameworkError(SentinelError):
    pass


class UnsupportedContractFormatError(SentinelError):
    """Raised when a stored contract was written in a different format version."""


class MissingDependencyError(SentinelError):
    """Raised when an optional extra is required but not installed."""


class SchemaImportError(SentinelError):
    """Raised when scanned files cannot be imported, so the scan would be incomplete."""


class ConfigurationError(SentinelError):
    """Raised when a required setting is missing or invalid."""


class ContractStoreError(SentinelError):
    """Raised when the contract store cannot be reached or refuses a request."""


class NoContractsFoundError(SentinelError):
    """Raised when a scan finds no ``@contract`` classes and the command does not allow that."""


class SchemaParseError(SentinelError):
    """Raised when a ``@contract`` class cannot be turned into a contract."""


class InvalidContractError(SentinelError):
    """Raised when a stored contract cannot be read back."""
