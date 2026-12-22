class SentinelError(Exception):
    """Base for errors the CLI prints as one line instead of a traceback."""


class ConfigurationError(SentinelError):
    """A required setting is missing or invalid."""


class ContractStoreError(SentinelError):
    """The contract store cannot be reached or refuses a request."""


class InvalidContractError(SentinelError):
    """A stored contract cannot be read back."""


class MissingDependencyError(SentinelError):
    """A required optional extra is not installed."""


class NoContractsFoundError(SentinelError):
    """A scan found no ``@contract`` classes and the command does not allow that."""


class SchemaImportError(SentinelError):
    """Scanned files cannot be imported, so the scan would be incomplete."""


class SchemaParseError(SentinelError):
    """A ``@contract`` class cannot be turned into a contract."""


class UnsupportedContractFormatError(SentinelError):
    """A stored contract was written in a different format version."""


class UnsupportedFrameworkError(SentinelError):
    """A ``@contract`` class belongs to no supported schema framework."""
