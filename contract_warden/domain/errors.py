class ContractWardenError(Exception):
    """Base for errors the CLI prints as one line instead of a traceback."""


class ConfigurationError(ContractWardenError):
    """A required setting is missing or invalid."""


class ContractStoreError(ContractWardenError):
    """The contract store cannot be reached or refuses a request."""


class InvalidContractError(ContractWardenError):
    """A stored contract cannot be read back."""


class MissingDependencyError(ContractWardenError):
    """A required optional extra is not installed."""


class NoContractsFoundError(ContractWardenError):
    """A scan found no ``@contract`` classes and the command does not allow that."""


class SchemaImportError(ContractWardenError):
    """Scanned files cannot be imported, so the scan would be incomplete."""


class SchemaParseError(ContractWardenError):
    """A ``@contract`` class cannot be turned into a contract."""


class UnsupportedContractFormatError(ContractWardenError):
    """A stored contract was written in a different format version."""


class UnsupportedFrameworkError(ContractWardenError):
    """A ``@contract`` class belongs to no supported schema framework."""
