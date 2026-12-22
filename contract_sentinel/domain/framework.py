from enum import StrEnum

from contract_sentinel.domain.errors import UnsupportedFrameworkError


class Framework(StrEnum):
    MARSHMALLOW = "marshmallow"


def detect_framework(cls: type) -> Framework:
    """Return the framework whose package defines one of the base classes of *cls*."""
    for base in cls.__mro__:
        top_level_package = base.__module__.split(".")[0]
        if top_level_package == "marshmallow":
            return Framework.MARSHMALLOW
    raise UnsupportedFrameworkError(
        f"Cannot detect schema framework for '{cls.__name__}'. "
        f"Supported frameworks: {', '.join(Framework)}."
    )
