from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


class Role(StrEnum):
    """Declares whether a schema class acts as a data producer or consumer."""

    PRODUCER = "producer"
    CONSUMER = "consumer"


@dataclass(frozen=True)
class ContractMeta:
    """Immutable metadata attached to a class by the ``@contract`` decorator."""

    topic: str
    role: Role


def contract[T](topic: str, role: Role) -> Callable[[type[T]], type[T]]:
    """Class decorator that marks a schema as a contract participant.

    Sets ``__contract__`` on the decorated class to a :class:`ContractMeta`
    instance carrying the supplied *topic* and *role*.  No other attribute on the
    class is modified.

    Usage::

        @contract(topic="orders.created", role=Role.PRODUCER)
        class OrderSchema(Schema):
            ...
    """
    meta = ContractMeta(topic=topic, role=role)

    def decorator(cls: type[T]) -> type[T]:
        cls.__contract__ = meta  # type: ignore[attr-defined]
        return cls

    return decorator
